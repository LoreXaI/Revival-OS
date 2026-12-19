/* Banco host deterministico. Nessun accesso al dispositivo. */
#include "oracle.h"

static _Alignas(65536) u32 regs[0x30000 / 4];
static void *late_addr;
static unsigned late_port;
static void late_response(void);
static bool bad_ack, lost_read;
static unsigned reads, writes, ack, ack_count;
static u32 *reg32(void *addr)
{
    uintptr_t offset = (uintptr_t)addr - (uintptr_t)regs;
    assert(offset < sizeof(regs) && !(offset & 3));
    return &regs[offset / 4];
}

static u32 readl(void *addr)
{
    u32 value = *reg32(addr);
    void *port0 = (void *)regs + SATAHC0_REG_BASE + MV_SATAHC_ARBTR_REG_SZ;
    if (!lost_read || addr != port0 + EDMA_RSP_Q_OUT_PTR)
        ++reads;
    if (addr == late_addr) {
        late_addr = NULL;
        late_response();
    }
    return value;
}

static void writel(u32 value, void *addr)
{
    ++writes;
    if (addr == (void *)regs + SATAHC0_REG_BASE + HC_IRQ_CAUSE) {
        ++ack_count;
        if (bad_ack)
            value |= DMA_IRQ;
        ack = value;
        *reg32(addr) &= value;
    } else {
        unsigned offset = ((uintptr_t)addr - (uintptr_t)regs) % MV_PORT_REG_SZ;
        if (offset == EDMA_CMD && value == EDMA_DS)
            value = 0;  /* arresto immediato */
        *reg32(addr) = value;
    }
}

#include <driver.h>

static struct ata_host host;
static struct mv_host_priv hp;
static struct ata_port ports[4];
static struct mv_port_priv pp[4];
static struct ata_device dev[4];
static struct ata_port_operations ops;
static struct mv_crqb req[4][32];
static struct mv_crpb rsp[4][32];
static struct mv_sg table[4][32][4];
#define HC(reg) (*reg32(hp.base + SATAHC0_REG_BASE + (reg)))
#define PORT(p, reg) (*reg32(mv_ap_base(&ports[p]) + (reg)))

static void clear_counts(void)
{
    ack_count = ack = reads = writes = errors = barriers = 0;
    delays = admin_calls = ata_warnings = 0;
}

static void setup(unsigned n, unsigned count, unsigned usecs)
{
    assert(n == 2 || n == 4);
    memset(regs, 0, sizeof(regs));
    memset(req, 0, sizeof(req));
    memset(rsp, 0, sizeof(rsp));
    memset(pp, 0, sizeof(pp));
    hp = (struct mv_host_priv){
        .base = regs, .n_ports = n, .hp_flags = MV_HP_GEN_IIE |
            (n == 2 ? MV_HP_FLAG_SOC | MV_HP_ERRATA_60X1C0 : MV_HP_PCIE | MV_HP_CUT_THROUGH)
    };
    hp.main_irq_mask_addr = hp.base + (n == 2 ? SOC_HC_MAIN_IRQ_MASK : PCI_HC_MAIN_IRQ_MASK);
    hp.main_irq_cause_addr = hp.base + (n == 2 ? SOC_HC_MAIN_IRQ_CAUSE : PCI_HC_MAIN_IRQ_CAUSE);
    host = (struct ata_host){.private_data = &hp};
    mv_set_main_irq_mask(&host, 0, PCI_ERR);
    mv_set_irq_coalescing(&host, count, usecs);
    for (unsigned p = 0; p < n; ++p) {
        struct ata_port *ap = host.ports[p] = &ports[p];
        *ap = (struct ata_port){
            .host = &host, .private_data = &pp[p], .flags = MV_GEN_IIE_FLAGS,
            .port_no = p, .ops = &ops, .link.ap = ap,
        };
        dev[p].link = &ap->link;
        pp[p].crqb = req[p];
        pp[p].crpb = rsp[p];
        pp[p].crqb_dma = 0x12000000u + p * 0x10000u;
        pp[p].crpb_dma = pp[p].crqb_dma + 0x4000;
        for (unsigned t = 0; t < 32; ++t) {
            pp[p].sg_tbl[t] = table[p][t];
            pp[p].sg_tbl_dma[t] = 0x24000000u + (32 * p + t) * 4096;
        }
        PORT(p, EDMA_STATUS) = EDMA_STATUS_IDLE | EDMA_STATUS_CACHE_EMPTY;
        mv_save_cached_regs(ap);
        mv_edma_cfg(ap, 0, 0);
        mv_start_edma(ap, mv_ap_base(ap), &pp[p], ATA_PROT_NCQ);
    }
    clear_counts();
}

static void issue(unsigned p, unsigned t)
{
    struct ata_port *ap = &ports[p];
    assert(t < 31 && !(ap->qc_active & (1u << t)));
    bool restart = !(pp[p].pp_flags & MV_PP_FLAG_EDMA_EN);
    struct ata_queued_cmd *qc = &ap->qcmd[t];
    /* Un segmento sintetico a cavallo dei 64 KiB, un secondo di 64 KiB esatti. */
    static struct scatterlist sg[] = {{0x12f000, 8192}, {0x150000, 65536}};
    *qc = (struct ata_queued_cmd){
        .ap = ap, .dev = &dev[p], .hw_tag = t, .flags = ATA_QCFLAG_DMAMAP,
        .sg = sg, .n_elem = 2, .nbytes = 73728, .sect_size = 4096,
        .tf = {.protocol = ATA_PROT_NCQ, .command = t % 2 ? ATA_CMD_FPDMA_WRITE : ATA_CMD_FPDMA_READ,
               .flags = t % 2 ? ATA_TFLAG_WRITE : 0, .nsect = t << 3,
               .feature = 18, .device = 0x40, .lbal = 0x12, .hob_lbal = 0x34}
    };
    assert(!mv_qc_defer(qc));
    ap->qc_active |= 1u << t;
    ap->nr_active_links = 1;
    struct mv_crqb_iie *q = (void *)&req[p][pp[p].req_idx];
    assert(!mv_qc_prep_iie(qc) && barriers == 1 && !writes);
    assert(q->addr == pp[p].sg_tbl_dma[t] && !q->addr_hi);
    assert(q->flags == ((t << 17) | (t << 1) | !(t % 2)));
    assert(q->ata_cmd[0] == (0x12000000u | ((0x60 + t % 2) << 16)));
    assert(q->ata_cmd[1] == 0x40000012 && q->ata_cmd[2] == 0x34 && q->ata_cmd[3] == t << 3);
    const struct mv_sg expected[] = {
        {0x12f000, 4096, 0, 0}, {0x130000, 4096, 0, 0}, {0x150000, 0x80000000u, 0, 0}
    };
    assert(!memcmp(table[p][t], expected, sizeof(expected)));
    assert(!mv_qc_issue(qc));
    assert(ack_count == restart);
    if (restart)
        assert(ack == ~(0x101u << p));
}

static void post(unsigned p, unsigned t, unsigned status)
{
    assert(t < 31 && status < 256);
    PORT(p, EDMA_REQ_Q_OUT_PTR) = PORT(p, EDMA_REQ_Q_IN_PTR) & 0x3e0;
    unsigned index = PORT(p, EDMA_RSP_Q_IN_PTR) >> 3;
    assert(index < 32 && (index + 1) % 32 != pp[p].resp_idx);
    rsp[p][index] = (struct mv_crpb){.id = t | 0x8000, .flags = (status << 8) | 0xff};
    PORT(p, EDMA_RSP_Q_IN_PTR) = ((index + 1) % 32) << 3;
}

static void late_response(void)
{
    post(late_port, 7, 0x50);
    *reg32(hp.main_irq_cause_addr) |= DONE_IRQ << (late_port * 2);
    HC(HC_IRQ_CAUSE) |= DMA_IRQ << late_port;
}

static unsigned interrupt(u32 main, u32 hc, unsigned inject)
{
    *reg32(hp.main_irq_cause_addr) = main;
    HC(HC_IRQ_CAUSE) = hc;
    if (inject) {
        assert(inject <= 6 && !HC(HC_IRQ_COAL_IO_THRESHOLD));
        late_port = (inject - 1) / 3;
        void *points[] = {hp.main_irq_cause_addr, &HC(HC_IRQ_CAUSE), &PORT(0, EDMA_RSP_Q_IN_PTR)};
        late_addr = points[(inject - 1) % 3];
    }
    unsigned handled = mv_interrupt(0, &host);
    assert(!late_addr && !host.lock && ack_count == handled);
    return handled;
}

static unsigned admin(unsigned p, unsigned smart)
{
    struct ata_port *ap = &ports[p];
    struct ata_queued_cmd qc = {
        .ap = ap, .dev = &dev[p], .nbytes = 512, .sect_size = 512,
        .tf = {.protocol = smart ? ATA_PROT_PIO : ATA_PROT_NODATA,
               .command = smart ? 0xb0 : ATA_CMD_FLUSH_EXT}
    };
    if (mv_qc_defer(&qc))
        return 0;
    assert(!mv_qc_prep_iie(&qc) && !mv_qc_issue(&qc));
    assert(!delays && !ata_warnings && admin_calls == 1);
    assert(ack_count == 1 && ack == ~(0x101u << p));
    /* Fine polling esterna, link restituito a libata. */
    if (qc.flags & ATA_QCFLAG_CLEAR_EXCL)
        ap->excl_link = NULL;
    return 1;
}

static void controls(void)
{
    setup(4, 0, 0);
    for (unsigned flags = 0; flags <= UINT16_MAX; ++flags) {
        struct mv_crpb entry = {.flags = flags};
        bool valid = !(flags & 0xa900);
        assert(mv_process_crpb_response(&ports[0], &entry, 0, 1) == valid);
        assert(mv_process_crpb_response(&ports[0], &entry, 0, 0) ==
               (valid && !(flags & 0xfb)));
    }
    issue(0, 7);
    clear_counts();
    assert(!admin(0, 0) && !reads && !writes && !admin_calls);
    assert(ports[0].excl_link == &ports[0].link);
    post(0, 7, 0x50);
    assert(interrupt(2, 1, 0));
    clear_counts();
    assert(admin(0, 0) && !ports[0].excl_link);

    /* Due CRPB, una sola risposta valida, poi passaggio al gestore errori. */
    setup(2, 0, 0);
    issue(0, 2);
    clear_counts();
    issue(0, 7);
    post(0, 2, 0x51);
    post(0, 7, 0x50);
    assert(interrupt(3, 1, 0) && errors == 1 && pp[0].resp_idx == 2);
    assert(ports[0].qc_active == 4 && !ata_warnings);

    /* Un tag estraneo invalida l'intero lotto in ata_qc_complete_multiple. */
    setup(4, 0, 0);
    issue(0, 1);
    post(0, 1, 0x50);
    post(0, 2, 0x50);
    assert(interrupt(2, 1, 0) && ata_warnings == 1 && pp[0].resp_idx == 2);
    assert(ports[0].qc_active == 2);
}

static void snapshot(unsigned handled)
{
    printf("%u %u %u %u %u %u %u %u %u %u", hp.main_irq_mask,
           *reg32(hp.main_irq_mask_addr), HC(HC_IRQ_COAL_IO_THRESHOLD),
           HC(HC_IRQ_COAL_TIME_THRESHOLD), reads, writes, ack, handled, errors, HC(HC_IRQ_CAUSE));
    for (int p = 0; p < hp.n_ports; ++p) {
        assert(PORT(p, EDMA_REQ_Q_IN_PTR) == (pp[p].crqb_dma | pp[p].req_idx << 5));
        assert(PORT(p, EDMA_RSP_Q_OUT_PTR) == (pp[p].crpb_dma | pp[p].resp_idx << 3));
        printf(" %u %u %u %u %u", pp[p].req_idx, PORT(p, EDMA_REQ_Q_OUT_PTR) >> 5,
               PORT(p, EDMA_RSP_Q_IN_PTR) >> 3, pp[p].resp_idx, (u32)ports[p].qc_active);
    }
    unsigned enabled = 0;
    for (int p = 0; p < hp.n_ports; ++p)
        if (pp[p].pp_flags & MV_PP_FLAG_EDMA_EN) {
            assert(pp[p].pp_flags & MV_PP_FLAG_NCQ_EN);
            enabled |= 1u << p;
        }
    printf(" %u\n", enabled);
}

int main(int argc, char **argv)
{
    if (argc == 1)
        controls();
    bad_ack = argc == 2 && !strcmp(argv[1], "bad_ack");
    lost_read = argc == 2 && !strcmp(argv[1], "lost_read");
    assert(argc == 1 || bad_ack || lost_read);
    char op;
    unsigned a, b, c;
    int fields;
    while ((fields = scanf(" %c %u %u %u", &op, &a, &b, &c)) != EOF) {
        assert(fields == 4);
        clear_counts();
        unsigned handled = 0;
        if (op == 'I' || op == 'P' || op == 'A')
            assert(a < hp.n_ports);
        switch (op) {
        case 'A': assert(admin(a, b)); break;
        case 'N': setup(a, b, c); break;
        case 'I': issue(a, b); break;
        case 'P': post(a, b, c); break;
        case 'Q': handled = interrupt(a, b, c); break;
        default: abort();
        }
        assert(!ata_warnings && !delays && admin_calls == (op == 'A'));
        snapshot(handled);
    }
    return 0;
}
