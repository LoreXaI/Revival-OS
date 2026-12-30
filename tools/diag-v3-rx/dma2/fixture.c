/*
 * Host-only extension of ../dma/fixture.c. The mode provider is a stub.
 * The actual driver functions are extracted by replay.py from patched H3.
 */
struct tx_queue { int unused; };
#define ETH_DATA_LEN 1500
static unsigned latch, mode, nmode, ncount, seen, eligible, successful;
static int batch, flip_at, next_mode;
static void descriptor_ready(void);
#define REFERENCE (latch == 0)
#define PREFIX (latch == 2)
#include "base.inc"

static struct net_device other, *selected = &net;

unsigned int revival_cb_mode(struct net_device *dev)
{
    assert(dev == port.dev && dev->mtu == ETH_DATA_LEN);
    nmode++;
    return selected == dev ? mode : 0;
}

void revival_cb_count(struct net_device *dev, unsigned int m,
                      unsigned int descriptors, unsigned int candidates, unsigned int copies)
{
    assert(dev == port.dev && m == latch && (m == 1 || m == 2));
    assert(descriptors > 0 && descriptors <= 16 && candidates <= descriptors && copies <= candidates);
    ncount++;
    seen += descriptors;
    eligible += candidates;
    successful += copies;
}

static void descriptor_ready(void)
{
    read_barrier++;
    if (!batch)
        return;
    int slot = q.rx_curr_desc;
    int type = slot % 8;
    if (slot == flip_at)
        mode = next_mode;  /* Control changes after the quantum snapshot. */
    rx = slots[slot];
    count = desc[slot].byte_cnt;
    memcpy(original, rx->base, rx->size);
    expected_copy = latch && (type == 1 || type == 7);
    fault = type == 2 ? ALLOC_SMALL : type == 6 ? ALIGN_SMALL : NORMAL;
}

/* Mock control and MMIO boundaries only. In particular a command to stop
 * hardware does not deallocate mappings. Only rxq_deinit may do so. */
struct work_struct { int unused; };
struct platform_device { int unused; };
static int running, carrier, link_up, reopen_fail, resets, starts, stops_tx, wakes_tx;
#define netdev_priv(dev) (&port)
#define platform_get_drvdata(dev) (&port)
#define container_of(p,t,m) (&port)
#define netif_running(dev) running
#define netif_carrier_ok(dev) carrier
#define netif_carrier_on(dev) (carrier = 1)
#define netif_carrier_off(dev) (carrier = 0)
#define netif_tx_stop_all_queues(dev) (stops_tx++)
#define netif_tx_wake_all_queues(dev) (wakes_tx++)
#define netdev_info(...) ((void)0)
#define txq_reclaim(...) ((void)0)
#define txq_reset_hw_ptr(...) ((void)0)
#define tx_set_rate(...) ((void)0)
#define mv643xx_eth_recalc_skb_size(...) ((void)0)
#define LINK_UP 1
#define PORT_SPEED_MASK 6
#define PORT_SPEED_10 0
#define PORT_SPEED_100 2
#define PORT_SPEED_1000 4
#define FULL_DUPLEX 8
#define FLOW_CONTROL_ENABLED 16
static unsigned mock_link(void) { return link_up; }
#define rdlp(mp,reg) mock_link()
#define wrlp(...) ((void)0)
#define WRITE_ONCE(x,v) ((x) = (v))

static void port_reset(struct mv643xx_eth_private *mp)
{
    assert(mp == &port);
    resets++;
}
static void port_start(struct mv643xx_eth_private *mp)
{
    assert(mp == &port);
    starts++;
}
static int mv643xx_eth_stop(struct net_device *dev)
{
    assert(dev == &net && running);
    teardown();
    running = 0;
    return 0;
}
static int mv643xx_eth_open(struct net_device *dev)
{
    int mtu = dev->mtu;
    assert(!running && dev == &net);
    if (reopen_fail)
        return -1;
    begin(16, 1536, 0);
    net.mtu = mtu;
    running = 1;
    return 0;
}
#include "controls.inc"

static void mixed(unsigned initial, int flip, int next, int stop)
{
    static const int sizes[] = {1520,72,72,96,72,17,95,128};
    mode = latch = initial;
    next_mode = next;
    flip_at = flip;
    begin(16, 1536, 0);
    unsigned before_select = nmode, before_count = ncount, before_seen = seen;
    unsigned before_eligible = eligible, before_copy = successful;
    for (int i = 0; i < 16; i++) {
        struct sk_buff *s = slots[i];
        s->pfmemalloc = i%8 == 3;
        for (int j = 0; j < s->size; j++)
            s->base[j] = (u8)(i*11+j+initial);
        desc[i].byte_cnt = sizes[i%8];
        desc[i].cmd_sts = RX_FIRST_DESC | RX_LAST_DESC |
            (i%8 == 4 ? ERROR_SUMMARY : 0) | (sizes[i%8]&1 ? LAYER_4_CHECKSUM_OK : 0);
    }
    batch = 1;
    int attempts = attempt, sent = delivered;
    assert(rxq_process(&q, 0) == 0 && nmode == before_select);
    assert(rxq_process(&q,16) == 16 && nmode == before_select+1);
    assert(mode == (unsigned)next && seen == before_seen + (initial ? 16 : 0));
    assert(ncount == before_count + !!initial && eligible == before_eligible + (initial ? 8 : 0));
    assert(successful == before_copy + (initial ? 4 : 0));
    assert(attempt == attempts + (initial ? 8 : 0) && delivered == sent + 12);
    assert(q.rx_parked == (initial ? 4 : 0));
    batch = 0;
    invariant();

    /* Allocation hole before a parked slot remains a hole at map failure.
     * Changing mode must not lose the old mapping or change its refill credit. */
    latch = next;
    refill(16, MAP_RX);
    assert(!q.rx_desc_count && port.oom);
    if (!stop) {
        refill(16, ALLOC_RX);
        assert(!q.rx_desc_count && port.oom);
        refill(16, NORMAL);
        assert(q.rx_desc_count == 16 && !q.rx_parked);
        receive(72, RX_FIRST_DESC|RX_LAST_DESC, NORMAL);
    }
    teardown();
}

static void lifecycle(unsigned active, int branch)
{
    mode = latch = active;
    begin(16, 1536, 0);
    receive(72, RX_FIRST_DESC|RX_LAST_DESC, NORMAL);
    assert(q.rx_parked == 1);
    mode = latch = 0;
    running = carrier = 1;
    link_up = 0;
    handle_link_event(&port);
    assert(!carrier && q.rx_parked == 1);
    link_up = LINK_UP;
    handle_link_event(&port);
    assert(carrier && q.rx_parked == 1);
    starts = resets = stops_tx = wakes_tx = 0;
    tx_timeout_task(NULL);
    assert(starts == 1 && resets == 1 && stops_tx == 1 && wakes_tx == 1);
    invariant();
    if (branch == 0) {
        mv643xx_eth_shutdown(NULL);
        assert(resets == 2 && q.rx_parked == 1);
        invariant();
        /* Shutdown itself did not free the queue. Simulate subsequent close. */
        mv643xx_eth_stop(&net);
    } else {
        reopen_fail = branch == 2;
        assert(!mv643xx_eth_change_mtu(&net, 1492));
        assert(stopped == reopen_fail && running != reopen_fail && !q.rx_parked);
        if (!reopen_fail) {
            assert(net.mtu == 1492);
            mode = active;
            unsigned reads = nmode;
            receive(72, RX_FIRST_DESC|RX_LAST_DESC, NORMAL);
            assert(nmode == reads && !q.rx_parked);
            mv643xx_eth_stop(&net);
        }
    }
    assert(maps == unmaps);
}

int main(int argc, char **argv)
{
    assert(argc == 2);
    mode = latch = atoi(argv[1]);
    if (mode <= 2) {
        corpus();
        assert(seen == (mode ? processed : 0) && successful == copied);
        assert(ncount == seen); /* Corpus consumes one descriptor per call. */
        printf("{\"selector_calls\":%u,\"counts\":%u,\"seen\":%u,\"eligible\":%u,\"copied\":%u}\n",
               nmode, ncount, seen, eligible, successful);
        return 0;
    }
    /* Wrong port and out-of-contract modes fail closed. */
    latch = 0;
    for (unsigned m = 1; m <= 3; m++) {
        selected = m == 3 ? &net : &other;
        mode = m;
        begin(1,1536,0);
        receive(72, RX_FIRST_DESC|RX_LAST_DESC, NORMAL);
        assert(!q.rx_parked && !ncount);
        teardown();
    }
    unsigned runs = 0;
    for (unsigned initial = 0; initial <= 2; initial++)
        for (int next = 0; next <= 2; next++)
            for (int pos = 0; pos < 16; pos++)
                for (int stop = 0; stop < 2; stop++) {
                    mixed(initial, pos, next, stop);
                    runs++;
                }
    for (unsigned initial = 1; initial <= 2; initial++)
        for (int branch = 0; branch < 3; branch++)
            lifecycle(initial, branch);
    assert(maps == unmaps && successful == copied);
    printf("{\"mixed\":%u,\"lifecycle\":6,\"maps\":%u,\"unmaps\":%u,\"teardowns\":%u}\n",
           runs, maps, unmaps, stops);
    return 0;
}
