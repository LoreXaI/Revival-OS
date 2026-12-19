// Linux 6.12.119 function extracts. Synthetic descriptors and stack, no hardware.
#include <assert.h>
#include <stdint.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
// The mock ring uses the little-endian descriptor layout.
#undef __BIG_ENDIAN
#ifndef __LITTLE_ENDIAN
#define __LITTLE_ENDIAN 1
#endif

typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32, dma_addr_t;
typedef int spinlock_t;
typedef enum { IRQ_NONE, IRQ_HANDLED } irqreturn_t;
struct netdev_queue { bool locked, stopped; };
struct net_device_stats { int tx_errors, rx_packets, rx_bytes, rx_errors, rx_dropped; };
struct net_device {
    int napi_defer_hard_irqs;
    unsigned long gro_flush_timeout;
    struct net_device_stats stats;
    struct netdev_queue q[8];
    bool up;
};
struct timer_list { int due; };
struct sk_buff { char data[2048]; int ip_summed, protocol; };
struct napi_struct {
    unsigned long state, timer;
    struct net_device *dev;
    int defer_hard_irqs_count, gro_bitmask, poll_list, list_owner;
    bool scheduled, missed;
};
struct sk_buff_head { int queued; };
struct mib_counters { int x; };
struct work_struct { int x; };
#define __iomem
#define BIT(i) (1u << (i))
#include "types.h"
static struct mv643xx_eth_private p;
static struct net_device dev;
static struct sk_buff mock_skb, *buffers[8][128];
static struct tx_desc tx[8][512];
static struct rx_desc rx[8][128];
static char maps[8][512];
static u32 reg[1024];
static int calls, polls, completed, armed, accepts, txdone, forced, refs, freed, wakes;
static int fails, initial, tx_start, rx_start, ref_start, budget_now, first_rx, raw_after;
static unsigned mmio_reads, mmio_writes, queue_locks, alloc_attempts;
#define netdev_priv(d) ((void)(d), &p)
#define container_of(n,t,m) (assert((n) == &p.m), &p)
#define from_timer(mp,t,m) (assert((t) == &p.m), &p)
#define txq_to_mp(q) (&p)
#define rxq_to_mp(q) (&p)
#define netdev_get_tx_queue(d,i) (&(d)->q[i])
#define __netif_tx_lock_bh(n) do { assert(!(n)->locked); (n)->locked=true; ++queue_locks; } while(0)
#define __netif_tx_unlock_bh(n) do { assert((n)->locked); (n)->locked=false; } while(0)
#define __netif_tx_lock(n,...) __netif_tx_lock_bh(n)
#define __netif_tx_unlock(n) __netif_tx_unlock_bh(n)
#define netif_tx_queue_stopped(n) ((n)->stopped)
#define netif_tx_wake_queue(n) do { assert((n)->locked); ++wakes; (n)->stopped=false; } while(0)
#define netif_carrier_ok(d) ((d)->up)
#define netif_carrier_on(d) ((d)->up=true)
#define netif_carrier_off(d) ((d)->up=false)
#define netdev_info(d,...) do { if (0) printf(__VA_ARGS__); } while (0)
#define netdev_err(...) ((void)0)
#define net_ratelimit() 0
#define IS_TSO_HEADER(q,addr) ((addr)==123)
#define DESC_DMA_MAP_PAGE 1
#define dma_unmap_single(...) ((void)0)
#define dma_unmap_page(...) ((void)0)
#define dma_map_single(d,ptr,size,dir) ((u32)(size))
#define WARN_ON(x) (x)
static struct sk_buff *__skb_dequeue(struct sk_buff_head *h) {
    assert(h->queued > 0);
    --h->queued;
    return &mock_skb;
}
#define dev_consume_skb_any(s) (++freed)
#define dev_kfree_skb(...) ((void)0)
#define skb_reserve(...) ((void)0)
#define SKB_DMA_REALIGN 0
#define netdev_alloc_skb(...) (++alloc_attempts, fails ? NULL : (++refs, &mock_skb))
#define skb_end_pointer(s) ((s)->data+sizeof (s)->data)
#define skb_put(...) ((void)0)
#define eth_type_trans(...) 0
#define CHECKSUM_UNNECESSARY 1
#define napi_gro_receive(...) ((void)0)
#define rmb() ((void)0)
#define wmb() ((void)0)
#define min(x,y) ((x)<(y)?(x):(y))
#define fls(x) (32 - __builtin_clz(x))
#define likely(x) (x)
#define unlikely(x) (x)
#define BUG() assert(0)
#define HZ 100
#define jiffies 10
#define mod_timer(t,x) ((t)->due=(x))
#define del_timer(t) ((t)->due=0)
#define rdlp(mp,a) ((void)(mp),rd(a))
#define wrlp(mp,a,v) ((void)(mp),wr(a,v))

// Compare the simulated device, rings and pending work at the same program
// point. Exclude observation counters and the fixture's termination limits.
// No input is waiting to be injected by the reclaim wrapper at these points.
static void check_cycle(bool capture) {
    assert(!raw_after && !fails && p.napi.scheduled && !reg[INT_MASK]);
    assert(!completed && !armed && !dev.stats.rx_packets && !refs && !forced);
#define COMPARE(obj) do { \
    static unsigned char snapshot[sizeof(obj)]; \
    if (capture) memcpy(snapshot, &(obj), sizeof(obj)); \
    else assert(!memcmp(snapshot, &(obj), sizeof(obj))); \
} while (0)
    COMPARE(p);
    COMPARE(dev);
    COMPARE(reg);
    COMPARE(tx);
    COMPARE(rx);
    COMPARE(buffers);
    COMPARE(maps);
    COMPARE(mock_skb);
#undef COMPARE
}

// A persistent foreign EXT bit forces the same branch within the first
// callback. Check each main/extended pair and reject any MMIO write.
static int watch, main_reads, ext_reads;
static u32 rd(int a) {
    ++mmio_reads;
    if (watch) {
        assert(polls == 1 && budget_now == 64 && !txdone);
        assert(reg[INT_CAUSE_EXT] == (1u << 15) && !reg[INT_CAUSE]);
        assert(!p.work_tx && !p.work_tx_end && !p.work_rx && !p.work_rx_refill && !p.work_link);
        if (a == INT_CAUSE) {
            assert(main_reads == ext_reads);
            check_cycle(main_reads == 0);
            if (++main_reads == 1024) {
                printf("summary-only cycle: poll=1 MAIN=%d EXT=%d writes=0\n",
                       main_reads, ext_reads);
                exit(64);
            }
        } else {
            assert(a == INT_CAUSE_EXT && main_reads == ext_reads + 1);
            ++ext_reads;
        }
    }

    return reg[a] | ((a == INT_CAUSE && reg[INT_CAUSE_EXT]) ? INT_EXT : 0);
}

static void wr(int a, u32 v) {
    ++mmio_writes;
    assert(!watch);
    if (a == INT_CAUSE || a == INT_CAUSE_EXT) {
        if (a == INT_CAUSE && (reg[a] & ~v & INT_RX) && !first_rx)
            first_rx = polls;
        reg[a] &= v;
    } else {
        if (a == INT_MASK && v) {
            assert(completed == armed + 1);
            ++armed;
        }
        reg[a] = v;
    }
}

static void napi_schedule(struct napi_struct *n) {
    if (n->scheduled) n->missed = true;
    n->scheduled = true;
}

// Compile the original Linux completion with a sequential scheduler and
// capture timer requests, GRO flush mode and immediate MISSED rescheduling.
#define READ_ONCE(x) (x)
#define WRITE_ONCE(x,y) ((x)=(y))
#define gro_normal_list(n) ((void)0)
#define napi_gro_flush(n,old) (gro_held=!!(old))
#define list_empty(p) (!*(p))
#define local_irq_save(f) ((f)=0)
#define local_irq_restore(f) assert(!(f))
#define list_del_init(p) (*(p)=0)
#define WARN_ON_ONCE(x) assert(!(x))
#define try_cmpxchg(p,v,w) (assert(*(p)==*(v)), *(p)=(w),true)
#define __napi_schedule(n) (++missed_polls)
#define ns_to_ktime(x) (x)
#define hrtimer_start(t,k,m) (*(t)=(k))
static int gro_held, missed_polls, last_done;
#define napi_complete_done observed_napi_complete_done
#include "napi.h"

#undef napi_complete_done
static bool napi_complete_done(struct napi_struct *n, int done) {
    ++completed;
    assert(n->scheduled && budget_now > 0);
    assert(done == dev.stats.rx_packets - rx_start + refs - ref_start + initial +
           (C1 ? 0 : txdone - tx_start));
    assert(!p.work_tx && !p.work_rx && !p.work_tx_end && !p.work_link);
    assert(!p.work_rx_refill || (p.oom && p.rx_oom.due));
    n->state = NAPIF_STATE_SCHED | (n->missed ? NAPIF_STATE_MISSED : 0);
    n->dev = &dev;
    last_done = done;
    bool ok = observed_napi_complete_done(n, done);
    n->scheduled = !!(n->state & NAPIF_STATE_SCHED);
    n->missed = !!(n->state & NAPIF_STATE_MISSED);
    accepts += ok;
    return ok;
}

#include "helpers.h"
// Wrap the real reclaim to count descriptors and inject a late RX interrupt.
static int observed(struct tx_queue *q, int credit, int force) {
    assert(credit > 0 && (force || credit <= 16));
    int n = txq_reclaim(q, credit, force);
    if (force) forced += n;
    else {
        txdone += n;
        if (raw_after && txdone >= raw_after) {
            reg[INT_CAUSE] |= INT_RX_0;
            raw_after = 0;
        }
    }
    return n;
}
#define txq_reclaim observed
#include "ops.h"

static void reset(void) {
    ++calls;
    memset(&p, 0, sizeof p);
    memset(&dev, 0, sizeof dev);
    memset(reg, 0, sizeof reg);
    polls = completed = armed = accepts = txdone = forced = 0;
    refs = freed = wakes = fails = initial = first_rx = raw_after = 0;
    mmio_reads = mmio_writes = queue_locks = alloc_attempts = 0;
    last_done = gro_held = missed_polls = 0;
    p.dev = &dev;
    dev.up = true;
    reg[PORT_STATUS] = LINK_UP;
    reg[INT_MASK] = p.int_mask = INT_EXT | INT_RX | INT_TX_END;
    p.txq_count = p.rxq_count = 8;
    for (int i = 0; i < 8; i++) {
        p.txq[i] = (struct tx_queue){.index = i, .tx_ring_size = 512, .tx_desc_area = tx[i],
                                  .tx_desc_mapping = maps[i], .tx_wake_threshold = 8};
        p.rxq[i] = (struct rx_queue){.index = i, .rx_ring_size = 128, .rx_desc_area = rx[i],
                                  .rx_skb = buffers[i], .rx_desc_count = 128};
        for (int j = 0; j < 128; j++) {
            rx[i][j].cmd_sts = BUFFER_OWNED_BY_DMA;
            buffers[i][j] = &mock_skb;
        }
    }
}

static void add_tx(int i, int n) {
    struct tx_queue *q = &p.txq[i];
    assert(q->tx_desc_count + n <= 512);
    for (int j = 0; j < n; j++) {
        tx[i][q->tx_curr_desc].cmd_sts = TX_ENABLE_INTERRUPT;
        q->tx_curr_desc = (q->tx_curr_desc + 1) % 512;
    }
    q->tx_desc_count += n;
    q->tx_skb.queued += n;
    reg[INT_CAUSE_EXT] |= 1u << i;
}

static void add_rx(int i, int n) {
    for (int j = 0; j < n; j++)
        rx[i][j] = (struct rx_desc){.cmd_sts = RX_FIRST_DESC | RX_LAST_DESC, .byte_cnt = 64};
    reg[INT_CAUSE] |= INT_RX_0 << i;
}

static void start(void) {
    assert(mv643xx_eth_irq(0, &dev) == IRQ_HANDLED);
    assert(!reg[INT_MASK] && p.napi.scheduled);
}

#ifndef TEST_TX_CREDIT
#define TEST_TX_CREDIT 64
#endif

static int peak_work, peak_tx_rx;
static int poll(int b) {
    ++polls;
    assert(polls < 1024 && p.napi.scheduled);
    tx_start = txdone;
    rx_start = dev.stats.rx_packets;
    ref_start = refs;
    budget_now = b;
    int before = armed;
    initial = !!(p.work_link && b);
    int ret = mv643xx_eth_poll(&p.napi, b);
    int regular = dev.stats.rx_packets - rx_start + refs - ref_start + initial;
    assert(regular >= 0 && regular <= b && ret >= regular && ret <= b);
    assert(txdone - tx_start <= (C1 && b ? TEST_TX_CREDIT : b) && armed == completed);
    int work = regular + txdone - tx_start;
    assert(work <= b + (C1 && b ? TEST_TX_CREDIT : 0));
    if (b == 64) {
        int tx_rx = txdone - tx_start + dev.stats.rx_packets - rx_start;
        if (work > peak_work) peak_work = work;
        if (tx_rx > peak_tx_rx) peak_tx_rx = tx_rx;
    }
    assert(C1 || ret == work);
    if (ret < b && C1) assert(ret == regular);
    if (ret == b) {
        assert(armed == before && p.napi.scheduled);
        if (b && regular < b && C1) assert(p.work_tx && txdone - tx_start == TEST_TX_CREDIT);
    } else {
        assert(armed == before + 1 && reg[INT_MASK] == p.int_mask);
    }
    for (int i = 0; i < 8; i++) assert(!dev.q[i].locked);
    return ret;
}

static void drain(int b) {
    while (p.napi.scheduled) poll(b);
    assert(accepts == 1 && !p.work_tx && !p.work_rx && !p.work_rx_refill);
    assert(!p.work_tx_end && !p.work_link && !p.oom && !p.rx_oom.due);
    assert(!reg[INT_CAUSE] && !reg[INT_CAUSE_EXT] && reg[INT_MASK] == p.int_mask);
    for (int i = 0; i < 8; i++) {
        assert(!p.txq[i].tx_desc_count && !p.txq[i].tx_skb.queued);
        assert(p.rxq[i].rx_desc_count == p.rxq[i].rx_ring_size);
    }
}

// In each sweep, first call the driver with zero budget, then verify the
// first positive-budget poll and drain any remaining work to completion.
static void sweep(void) {
    int longest = 0;
    int budgets[] = {1, 2, 15, 16, 17, 63, 64, 65, 128};
    int amounts[] = {0, 1, 15, 16, 17, 31, 32, 63, 64, 65, 127, 128, 129, 511, 512};
    int receives[] = {0, 1, 15, 16, 17, 31, 32, 33, 63, 64, 65, 128};
    for (unsigned i = 0; i < sizeof budgets / sizeof *budgets; i++)
    for (unsigned j = 0; j < sizeof amounts / sizeof *amounts; j++)
    for (unsigned k = 0; k < sizeof receives / sizeof *receives; k++) {
        int b = budgets[i], t = amounts[j], r = receives[k];
        reset();
        add_tx(0, t);
        add_rx(0, r);
        start();
        assert(!poll(0) && !txdone && !refs && !dev.stats.rx_packets && !armed);
        // A single eligible queue, no new events, all descriptors ready,
        // successful allocations and a fixed positive budget after poll(0).
        int groups = (t + 2 * r) / b;
        if (C1) {
            groups = 2 * r / b;
            if (t / 64 > groups) groups = t / 64;
        }
        for (int n = 1; n <= groups + 1; n++) {
            poll(b);
            assert(txdone == min(t, n * (C1 ? 64 : b)));
            int remain = n * b - (C1 ? 0 : txdone);
            assert(dev.stats.rx_packets == min(r, remain));
            assert(refs == min(r, remain - dev.stats.rx_packets));
            assert(p.napi.scheduled == (n <= groups));
            if (C1 && t >= n * 64) assert(p.work_tx && !armed);
        }
        drain(b);
        assert(polls == groups + 2 && completed == 1 && armed == 1);
        assert(txdone == t && freed == t && dev.stats.rx_packets == r && refs == r);
        if (polls - 1 > longest) longest = polls - 1;
        if (b == 64 && t == 63 && r == 16)
            printf("63 TX + 16 RX + 16 refill, positive polls=%d\n", polls - 1);
    }
    assert(longest == (C1 ? 257 : 769) && peak_work == (C1 ? 128 : 64));
    printf("finite inputs: max positive polls=%d max counted work at budget 64=%d\n",
           longest, peak_work);
}

static void edges(void) {
    // TX_END stays eligible after the reclaim credit is consumed.
    reset();
    add_tx(7, 65);
    add_tx(0, 5);
    add_rx(7, 1);
    add_rx(0, 1);
    reg[INT_CAUSE] |= INT_TX_END_0 | (INT_TX_END_0 << 7);
    start();
    dev.q[7].stopped = true;
    assert(poll(0) == 0 && !wakes && p.work_tx_end == 129 && p.work_tx == 129);
    assert(poll(64) == 64 && txdone == 64 && wakes == 1);
    assert(p.work_tx == 129 && p.work_tx_end == (C1 ? 0 : 1));
    assert(dev.stats.rx_packets == (C1 ? 2 : 0) && refs == (C1 ? 2 : 0));
    drain(64);
    assert(freed == 70 && refs == 2);

    // All TX queues draw from the same credit.
    reset();
    add_tx(7, 13);
    add_tx(2, 65);
    add_rx(2, 32);
    add_rx(0, 8);
    start();
    assert(poll(64) == 64 && txdone == 64 && !p.txq[7].tx_desc_count);
    assert(p.txq[2].tx_desc_count == 14 && dev.stats.rx_packets == (C1 ? 32 : 0));
    assert(refs == (C1 ? 32 : 0) && (p.work_rx & 1));
    drain(64);
    assert(freed == 78 && refs == 40);

    // The descriptor after the exact credit boundary still belongs to DMA.
    reset();
    add_tx(0, 65);
    tx[0][64].cmd_sts |= BUFFER_OWNED_BY_DMA;
    start();
    assert(poll(64) == 64 && txdone == 64 && p.work_tx);
    assert(poll(64) == 0 && !p.work_tx && p.txq[0].tx_desc_count == 1 && accepts == 1);
    tx[0][64].cmd_sts &= ~BUFFER_OWNED_BY_DMA;
    reg[INT_CAUSE_EXT] = 1;
    start();
    poll(64);
    assert(freed == 65 && accepts == 2);

    // One skb spans the credit boundary.
    reset();
    add_tx(0, 65);
    tx[0][63].cmd_sts = 0;
    p.txq[0].tx_skb.queued--;
    start();
    assert(poll(64) == 64 && txdone == 64 && freed == 63);
    drain(64);
    assert(freed == 64);

    // Forced link-down recovery is outside the normal TX credit.
    reset();
    add_tx(0, 65);
    reg[PORT_STATUS] = 0;
    for (int j = 0; j < 65; j++)
        tx[0][j].cmd_sts |= BUFFER_OWNED_BY_DMA;
    reg[INT_CAUSE_EXT] |= INT_EXT_LINK_PHY;
    start();
    assert(poll(0) == 0 && !forced && p.work_link && p.work_tx);
    assert(poll(1) == 1 && !txdone && forced == 65 && freed == 65);
    drain(64);

    // OOM during the last TX quantum with an intervening zero-budget poll.
    reset();
    add_tx(0, 65);
    add_rx(0, 1);
    fails = 1;
    start();
    assert(poll(64) == 64 && !p.rx_oom.due && !armed && !refs && p.oom == C1);
    assert(poll(0) == 0 && !p.oom && !armed && txdone == 64);
    poll(64);
    assert(p.oom && p.rx_oom.due == 20 && armed == 1 && p.work_rx_refill);
    fails = 0;
    p.rx_oom.due = 0;
    oom_timer_wrapper(&p.rx_oom);
    assert(poll(64) == 1 && !p.oom && !p.work_rx_refill && refs == 1);

    reset();
    add_rx(0, 1);
    fails = 1;
    start();
    assert(poll(64) == 1 && p.oom && p.rx_oom.due == 20);
    // Direct zero-budget call reproduces the old timer cancellation.
    assert(!mv643xx_eth_poll(&p.napi, 0) && !p.rx_oom.due && !p.oom && p.work_rx_refill);
    assert(!p.napi.scheduled && completed == 1);

    reset();
    add_tx(0, 1);
    start();
    napi_schedule(&p.napi);
    assert(poll(64) == (C1 ? 0 : 1) && completed == 1 && !accepts && armed == 1);
    drain(64);
    assert(armed == 2);
}

// Make RX visible in INT_CAUSE during reclaim, after the IRQ snapshot.
static void late(void) {
    for (int budget = 8; budget <= 128; budget *= 2) {
        int cases[] = {63, 64, 65, 129, 512};
        for (int i = 0; i < 5; i++) {
            int amount = cases[i];
            reset();
            add_tx(0, amount);
            add_rx(0, 1);
            reg[INT_CAUSE] = 0;
            start();
            raw_after = 1;
            drain(budget);
            assert(first_rx == 1 + amount / (C1 ? 64 : budget));
            assert(dev.stats.rx_packets == 1 && refs == 1 && freed == amount);
            if (amount == 65 || amount == 129)
                printf("TX=%d budget=%d late RX first ACK poll=%d\n", amount, budget, first_rx);
        }
    }
    reset();
    add_tx(0, 65);
    add_rx(0, 1);
    reg[INT_CAUSE] = 0;
    start();
    raw_after = 1;
    for (int i = 0; i < 32; i++) {
        assert(poll(64) == 64 && !first_rx && !dev.stats.rx_packets && p.work_tx);
        assert(txdone == (i + 1) * 64 && freed == txdone && !p.work_rx);
        assert(reg[INT_CAUSE] == INT_RX_0 && p.txq[0].tx_desc_count == 1);
        add_tx(0, 64);
        // After eight replenishments all 512 ring slots have been touched.
        // Repeat the same transition with another 64 TX between polls.
        if ((i + 1) % 8 == 0) check_cycle(i == 7);
    }
    // Stop supplying TX and require both the remaining TX and the raw RX
    // to be serviced within exactly two more positive-budget callbacks.
    drain(64);
    assert(first_rx == 34 && polls == 34 && completed == 1 && armed == 1);
    assert(dev.stats.rx_packets == 1 && refs == 1 && txdone == 2113 && freed == txdone);
    printf("same device state at polls 8/16/24/32, drain after input stops=2\n");
    printf("32 TX replenishments, first RX ACK poll=%d\n", first_rx);
}

// Single TX with defaults, defer only, defer with timeout, GRO, or MISSED.
static void completions(void) {
    for (int mode = 0; mode < 5; mode++) {
        reset();
        dev.napi_defer_hard_irqs = mode == 1 || mode == 2;
        dev.gro_flush_timeout = mode >= 2 ? 10000 : 0;
        p.napi.gro_bitmask = mode == 3;
        gro_held = missed_polls = 0;
        add_tx(0, 1);
        start();
        if (mode == 4) napi_schedule(&p.napi);
        assert(poll(64) == (C1 ? 0 : 1));
        assert(last_done == (C1 ? 0 : 1) && completed == 1 && armed == 1);
        assert(accepts == !(mode == 4 || (mode == 2 && !C1)));
        assert(missed_polls == (mode == 4));
        assert(p.napi.timer == ((!C1 && (mode == 2 || mode == 3)) ? 10000 : 0));
        assert(gro_held == (mode == 3 && !C1));
        printf("TX-only mode=%d done=%d accepts=%d rearmed=%d timer_ns=%lu "
               "keep_recent_gro=%d MISSED_repoll=%d\n",
               mode, last_done, accepts, armed, p.napi.timer, gro_held, missed_polls);
    }
    reset();
    add_tx(0, 1);
    start();
    assert(poll(64) == (C1 ? 0 : 1));
    reg[INT_CAUSE_EXT] = 1;
    start();
    assert(poll(64) == 0);
    assert(txdone == 1 && armed == 2 && accepts == 2 && freed == 1);
    printf("reassert TX after rearm with no descriptor: 2 HANDLED, 2 polls, 1 reclaim\n");
}

static void cost_case(const char *name, int transmit, int receive) {
    reset();
    peak_work = peak_tx_rx = 0;
    add_tx(0, transmit);
    add_rx(0, receive);
    start();
    drain(64);
    assert(txdone == transmit && dev.stats.rx_packets == receive);
    printf("%s,%s,%d,%u,%u,%u,%d,%u,%d,%d,%d,%d,%d,%d\n",
           name, C1 ? "C1" : "r4", polls, mmio_reads, mmio_writes, queue_locks,
           armed, alloc_attempts, txdone, dev.stats.rx_packets, refs, peak_tx_rx,
           peak_work, first_rx);
}

// Compare credits with a fixed NAPI budget and equal offered work. The
// register-only RX is exposed after the first group of TX reclaims.
static void compare_case(const char *name, int transmit, int receive,
                         int injections, bool raw) {
    int first_service = 0, first_refill = 0, last_tx = 0;
    int peak_tx = 0, peak_rx = 0, peak_refill = 0;
    int pending = 0, peak_locks = 0;
    const int total = transmit + injections * 64;
    reset();
    peak_work = peak_tx_rx = 0;
    if (transmit) add_tx(0, transmit);
    if (receive) add_rx(0, receive);
    if (raw) {
        reg[INT_CAUSE] = 0;
        raw_after = 1;
    }
    start();
    assert(p.work_rx == !!(receive && !raw));
    assert(p.work_tx == !!transmit);
    while (p.napi.scheduled) {
        unsigned locks = queue_locks;
        int ret = poll(64);
        int reclaimed = txdone - tx_start;
        int received = dev.stats.rx_packets - rx_start;
        int published = refs - ref_start;
        int acquired = queue_locks - locks;
        assert(reclaimed <= TEST_TX_CREDIT && received + published <= 64);
        if (reclaimed > peak_tx) peak_tx = reclaimed;
        if (received > peak_rx) peak_rx = received;
        if (published > peak_refill) peak_refill = published;
        if (acquired > peak_locks) peak_locks = acquired;
        if (received && !first_service) first_service = polls;
        if (published && !first_refill) first_refill = polls;
        if (reclaimed) last_tx = polls;

        if (polls <= injections) {
            assert(ret == 64 && !completed && p.work_tx);
            assert(reclaimed == TEST_TX_CREDIT);
            if (raw) assert(!first_service && reg[INT_CAUSE] == INT_RX_0);
            add_tx(0, 64);
            pending = p.txq[0].tx_desc_count;
            assert(pending == transmit + polls * (64 - TEST_TX_CREDIT));
        }
    }
    drain(64);
    assert(completed == 1 && armed == 1 && polls > injections);
    assert(txdone == total && freed == total && !forced && !raw_after);
    assert(dev.stats.rx_packets == receive && refs == receive);
    assert(alloc_attempts == (unsigned)receive && !dev.stats.rx_dropped);
    assert(first_service && first_refill);
    assert(!raw || first_rx == first_service);
    printf("%s,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%u,%u,%u,%d,%d,%d,%d\n",
           name, total, receive, refs, polls, injections, pending, last_tx,
           first_rx, first_service, first_refill, peak_tx, peak_rx, peak_refill,
           peak_tx_rx, peak_work, peak_locks, mmio_reads, mmio_writes, queue_locks,
           completed, armed, accepts, polls - injections);
}

int main(int argc, char **argv) {
    if (argc == 2 && !strcmp(argv[1], "credits")) {
        compare_case("mixed", 63, 40, 0, false);
        compare_case("balanced", 129, 64, 0, false);
        compare_case("rx-only", 0, 128, 0, false);
        compare_case("sustained-ready", 65, 40, 8, false);
        compare_case("sustained-raw", 65, 40, 8, true);
        return 0;
    }
    if (argc == 2 && !strcmp(argv[1], "cost")) {
        cost_case("mixed", 63, 40);
        cost_case("rx-full", 0, 128);
        return 0;
    }
    if (argc == 2 && !strcmp(argv[1], "persistent-ext")) {
        reset();
        reg[INT_CAUSE_EXT] = 1u << 15;
        start();
        watch = 1;
        (void)poll(64);
        abort();
    }

    printf("%s\n", C1 ? "C1" : "r4");
    sweep();
    edges();
    late();
    completions();
    printf("%s %d offline ring cases OK\n", C1 ? "C1" : "r4", calls);
}
