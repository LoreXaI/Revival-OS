/* Ambiente host per gli estratti r4. I rami estranei alla prova sono fatali. */
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#if __BYTE_ORDER__ != __ORDER_LITTLE_ENDIAN__
#error "Richiesto host little endian"
#endif
typedef uint8_t u8;
typedef uint16_t u16, __le16;
typedef uint32_t u32, __le32;
typedef uint64_t u64, dma_addr_t;
typedef int irqreturn_t;
#define __iomem
#define cpu_to_le32(x) ((u32)(x))
#define le16_to_cpu(x) (x)
#define likely(x) (x)
#define unlikely(x) (x)
#define WARN_ON(x) assert(!(x))
#define fallthrough __attribute__((fallthrough))
#define IRQ_RETVAL(x) (!!(x))
#define __ffs64 __builtin_ctzll
#define spin_lock(l) assert(!(*(l))++)
#define spin_unlock(l) assert((*(l))-- == 1)
#define spin_lock_irqsave(l,f) do { spin_lock(l); (f) = 0; } while (0)
#define spin_unlock_irqrestore(l,f) do { assert(!(f)); spin_unlock(l); } while (0)

/* Rappresentazioni locali per le sole uguaglianze e i bit libata usati. */
enum ata_completion_errors { AC_ERR_OK, AC_ERR_OTHER, AC_ERR_HSM, AC_ERR_DEV };
enum {
    ATA_FLAG_SATA = 1, ATA_FLAG_PIO_POLLING = 2, ATA_FLAG_NO_ATAPI = 4,
    ATA_FLAG_NCQ = 8, ATA_FLAG_PMP = 16, ATA_FLAG_ACPI_SATA = 32, ATA_FLAG_AN = 64,
    ATA_TFLAG_WRITE = 1, ATA_TFLAG_POLLING = 2,
    ATA_QCFLAG_DMAMAP = 1, ATA_QCFLAG_CLEAR_EXCL = 2,
    ATA_PROT_DMA, ATA_PROT_NCQ, ATA_PROT_PIO, ATA_PROT_NODATA,
    ATAPI_PROT_PIO, ATAPI_PROT_NODATA, ATA_DEFER_PORT, ATA_TAG_INTERNAL = 32,
    ATA_CMD_DSM = 0x06, ATA_CMD_READ_LOG_EXT = 0x2f, ATA_CMD_FLUSH_EXT = 0xea,
    ATA_CMD_FPDMA_READ = 0x60, ATA_CMD_FPDMA_WRITE = 0x61
};
#include <defs.h>
_Static_assert(sizeof(struct mv_crqb) == 32 && sizeof(struct mv_crqb_iie) == 32 &&
               sizeof(struct mv_crpb) == 8 && sizeof(struct mv_sg) == 16, "layout");

struct ata_host { struct ata_port *ports[4]; void *private_data; int lock; };
struct ata_link { struct ata_port *ap; unsigned pmp, active_tag; };
struct ata_device { struct ata_link *link; };
struct ata_taskfile {
    u8 protocol, command, feature, lbal, lbam, lbah, device;
    u8 hob_lbal, hob_lbam, hob_lbah, hob_feature, nsect, hob_nsect;
    u32 flags;
};
struct scatterlist { dma_addr_t addr; u32 len; };
struct ata_queued_cmd {
    struct ata_port *ap;
    struct ata_device *dev;
    struct ata_taskfile tf;
    struct scatterlist *sg;
    unsigned hw_tag, n_elem, nbytes, sect_size, flags;
};
struct ata_port_operations {
    int bmdma_setup;
    void (*qc_ncq_fill_rtf)(struct ata_port *, u64);
};
struct ata_port {
    struct ata_host *host;
    void *private_data;
    unsigned port_no, flags, nr_active_links, nr_pmp_links;
    struct ata_link link, *excl_link;
    struct ata_port_operations *ops;
    struct ata_queued_cmd qcmd[32];
    u64 qc_active;
};
#define for_each_sg(head,sg,n,i) for ((i)=0, (sg)=(head); (i)<(n); ++(i), ++(sg))
#define sg_dma_address(sg) ((sg)->addr)
#define sg_dma_len(sg) ((sg)->len)
#define ata_is_ncq(prot) ((prot) == ATA_PROT_NCQ)
static unsigned barriers, admin_calls, errors, ata_warnings, delays;
#define mb() (++barriers)
#define udelay(usecs) (delays += (usecs))
#define ata_port_err(...) (++ata_warnings)
#define mv_err_intr(ap) (++errors)
#define mv_handle_fbs_ncq_dev_err(ap) abort()
#define mv_get_active_qc(ap) (abort(), (struct ata_queued_cmd *)NULL)
#define ata_bmdma_port_intr(ap,qc) abort()
#define mv_unexpected_intr(ap,enabled) abort()
#define mv_pci_error(host,base) (abort(), 0)
#define mv_qc_issue_fis(qc) (abort(), 0)
#define ata_link_warn(...) abort()

static unsigned ata_bmdma_qc_issue(struct ata_queued_cmd *qc)
{
    assert(qc->tf.flags & ATA_TFLAG_POLLING);
    ++admin_calls;
    return 0;
}
static struct ata_queued_cmd *ata_qc_from_tag(struct ata_port *ap, unsigned tag)
{
    assert(tag < 31 && (ap->qc_active & (1u << tag)));
    return &ap->qcmd[tag];
}
static void ata_qc_complete(struct ata_queued_cmd *qc)
{
    qc->ap->qc_active &= ~(1u << qc->hw_tag);
    qc->ap->nr_active_links = !!qc->ap->qc_active;
}
