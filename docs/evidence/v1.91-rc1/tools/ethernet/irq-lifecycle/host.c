// Synthetic interrupt lines for the single-queue mv643xx_eth host fixture.
// No hardware timing, posted write, ring DMA or Linux scheduling simulation.
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <limits.h>
#include <errno.h>
#include <stdlib.h>

typedef uint8_t u8;
typedef uint32_t u32;
typedef uint64_t u64;
typedef bool spinlock_t;
typedef enum { IRQ_NONE, IRQ_HANDLED } irqreturn_t;
struct net_device { int irq; void *phydev; };
struct mib_counters { int unused; };
struct work_struct { int unused; };
struct timer_list { unsigned due; };
struct napi_struct { bool scheduled, missed; };
struct tx_queue { int unused; };
struct rx_queue { int unused; };
#define __iomem
#include "defs.h"

static struct mv643xx_eth_private p;
static struct net_device dev;
static u32 reg[256];
static bool independent, suppress, rcu, masks_dirty;
static unsigned tests, schedules, completes, writes, reads;
static unsigned sent, served;
static int late_storms, initial_storms;
static const char *test;
enum event { RX=1, END=2, TX=4, LINK=8, PHY=16, ALL=31 };
enum point { NEVER, DURING_COMPLETE, AFTER_EXT, AFTER_MAIN, BEFORE_ACK, AFTER_ACK };
static enum point hook;
static unsigned late;
enum completion { NORMAL, REFUSE, TIMER_WINS, STOP_WINS };
static enum completion action;
static void oom_timer_wrapper(struct timer_list *t);
static void stop_mask(void);

#define CHECK(expr) do { if (!(expr)) { \
    fprintf(stderr, "%s:%d %s line=%d suppress=%d test=%u sent=%u served=%u: %s\n", \
            __FILE__, __LINE__, test, independent, suppress, tests, sent, served, #expr); \
    exit(2); } } while (0)
#define BIT(i) (1u << (i))
#define GENMASK(h,l) (BIT((h)+1) - BIT(l))
#define unlikely(x) (x)
#define min(x,y) ((x) < (y) ? (x) : (y))
#define __ffs(x) __builtin_ctz(x)
#define READ_ONCE(x) (x)
#define WRITE_ONCE(x,y) ((x)=(y))
#define netdev_priv(d) ((void)(d), &p)
#define container_of(n,t,m) (assert((n) == &p.m), &p)
#define from_timer(mp,t,m) (assert((t) == &p.m), &p)
#define spin_lock_irq(l) do { CHECK(!*(l)); *(l)=true; } while (0)
#define spin_unlock_irq(l) do { CHECK(*(l)); *(l)=false; } while (0)
#define spin_lock_irqsave(l,f) do { (f)=0; spin_lock_irq(l); } while (0)
#define spin_unlock_irqrestore(l,f) do { CHECK(!(f)); spin_unlock_irq(l); } while (0)
#define rcu_read_lock() do { CHECK(!rcu); rcu=true; } while (0)
#define rcu_read_unlock() do { CHECK(rcu); rcu=false; } while (0)
#define HZ 100
#define jiffies 10
#define mod_timer(t,x) ((t)->due=(x))
#define timer_pending(t) ((t)->due)
#define add_timer(t) ((void)0)
#define del_timer_sync(t) ((t)->due=0)
#define request_irq(...) 0
#define free_irq(...) ((void)0)
#define netdev_err(...) ((void)0)
#define port_start(mp) ((void)0)
#define port_reset(mp) ((void)0)
#define mv643xx_eth_recalc_skb_size(mp) ((void)0)
#define mv643xx_eth_get_stats(dev) ((void)0)
#define mib_counters_update(mp) ((void)0)
#define rxq_init(mp,i) 0
#define txq_init(mp,i) 0
#define txq_deinit(q) ((void)0)
#define rxq_deinit(q) ((void)0)
#define netif_carrier_off(dev) ((void)0)
#define phy_stop(phy) abort()
#define synchronize_net() CHECK(!rcu)
#define napi_enable(n) ((n)->scheduled=false)
#define napi_disable(n) CHECK(!p.port_up && !reg[INT_MASK] && !reg[INT_MASK_EXT])
#define napi_is_scheduled(n) ((n)->scheduled)
#define txq_maybe_wake(q) ((void)0)

static void inject(unsigned ev)
{
    // One instance of each bit. Same-bit coalescing cannot be counted here.
    CHECK(!(sent & ev));
    sent |= ev;
    if (ev & RX) reg[INT_CAUSE] |= INT_RX_0;
    if (ev & END) reg[INT_CAUSE] |= INT_TX_END_0;
    if (ev & TX) reg[INT_CAUSE_EXT] |= 1;
    if (ev & LINK) reg[INT_CAUSE_EXT] |= BIT(16);
    if (ev & PHY) reg[INT_CAUSE_EXT] |= BIT(20);
}

static void trigger(enum point pt)
{
    if (hook == pt) {
        hook = NEVER;
        inject(late);
    }
}

static u32 cause(void)
{
    u32 ext = reg[INT_CAUSE_EXT];
    if (suppress) ext &= reg[INT_MASK_EXT];
    return reg[INT_CAUSE] | (ext ? INT_EXT : 0);
}

static bool asserted(void)
{
    return (cause() & reg[INT_MASK]) ||
           (independent && (reg[INT_CAUSE_EXT] & reg[INT_MASK_EXT]));
}

static u32 rd(unsigned a)
{
    ++reads;
    CHECK(a < 256);
#ifdef FAULT_HIDE_EXT
    // Negative control. Pretend that suppressing the summary also hides
    // the raw bank. A positive-budget poll must now miss a TX completion.
    if (suppress && a == INT_CAUSE_EXT && !reg[INT_MASK_EXT]) return 0;
#endif
    if (a == INT_MASK) masks_dirty = false;
    return a == INT_CAUSE ? cause() : reg[a];
}

static void wr(unsigned a, u32 v)
{
    ++writes;
    if (a == INT_MASK || a == INT_MASK_EXT) {
        CHECK(!v || p.port_up);
        reg[a] = v;
        masks_dirty = true;
        if (v) trigger(a == INT_MASK_EXT ? AFTER_EXT : AFTER_MAIN);
    } else {
        CHECK(a == INT_CAUSE || a == INT_CAUSE_EXT);
        trigger(BEFORE_ACK);
#ifdef FAULT_LOSE_LATE
        // Negative control. Clear even the bits that arrived after the read.
        reg[a] = 0;
#else
        reg[a] &= v;
#endif
        trigger(AFTER_ACK);
    }
}
#define rdlp(mp,a) rd(a)
#define wrlp(mp,a,v) wr(a,v)

static void napi_schedule(struct napi_struct *n)
{
    CHECK(p.port_up);
#ifdef STAGE_05B
    CHECK(!reg[INT_MASK] && !reg[INT_MASK_EXT] && !masks_dirty);
#endif
    ++schedules;
    if (n->scheduled) n->missed = true;
    n->scheduled = true;
}

static bool napi_complete_done(struct napi_struct *n, int done)
{
    CHECK(!p.irq_lock && rcu && n->scheduled);
    ++completes;
    trigger(DURING_COMPLETE);
    enum completion how = action;
    action = NORMAL;
    if (n->missed || how == REFUSE) {
        n->missed = false;
        return false;
    }
    n->scheduled = false;
    if (how == TIMER_WINS) oom_timer_wrapper(&p.rx_oom);
    if (how == STOP_WINS) stop_mask();
    return true;
}

static int txq_reclaim(struct tx_queue *q, int budget, int force)
{
    CHECK(q == p.txq && budget > 0 && !force);
    p.work_tx = 0;
    if (!(sent & TX) || (served & TX)) return 0;
    served |= TX;
    return 1;
}
static void txq_kick(struct tx_queue *q)
{
    CHECK(q == p.txq && (sent & END) && !(served & END));
    p.work_tx_end = 0;
    served |= END;
}
static void handle_link_event(struct mv643xx_eth_private *mp)
{
    unsigned bits = (sent & ~served) & (LINK | PHY);
    CHECK(bits);
    served |= bits;
}
static int rxq_process(struct rx_queue *q, int budget)
{
    CHECK(q == p.rxq && budget > 0 && (sent & RX) && !(served & RX));
    p.work_rx = 0;
    served |= RX;
    return 1;
}
static int rxq_refill(struct rx_queue *q, int budget) { return 0; }

#include "driver.h"

static irqreturn_t irq(void)
{
    CHECK(!p.irq_lock);
    irqreturn_t result = mv643xx_eth_irq(1, &dev);
    CHECK(!p.irq_lock);
    return result;
}

static void shared(void)
{
    unsigned prior = schedules, issued = writes;
    CHECK(irq() == IRQ_NONE);
    CHECK(prior == schedules && issued == writes);
}

static void ready(void)
{
    CHECK(p.port_up && !p.irq_lock && !rcu);
#ifdef STAGE_05B
    CHECK(!masks_dirty);
#endif
    CHECK(!p.napi.scheduled && !p.napi.missed);
    CHECK(reg[INT_MASK] == (INT_RX_0 | INT_TX_END_0 | INT_EXT));
    CHECK((reg[INT_MASK_EXT] & (INT_EXT_LINK_PHY | 1)) == (INT_EXT_LINK_PHY | 1));
    CHECK(!reg[INT_CAUSE] && !reg[INT_CAUSE_EXT] && !asserted());
    CHECK(!p.work_tx && !p.work_rx && !p.work_tx_end && !p.work_link);
#ifdef STAGE_05A
    CHECK(!p.irq_tx && !p.irq_rx && !p.irq_tx_end && !p.irq_link);
#endif
    CHECK(sent == served && hook == NEVER && action == NORMAL);
    shared();
}

static void start(const char *name)
{
    test = name;
    ++tests;
    memset(reg, 0, sizeof reg);
    memset(&p, 0, sizeof p);
    p.txq_count = p.rxq_count = 1;
    sent = served = schedules = completes = 0;
    hook = NEVER;
    action = NORMAL;
    CHECK(mv643xx_eth_open(&dev) == 0);
    ready();
}

static void masked(void)
{
    CHECK(p.napi.scheduled && !reg[INT_MASK]);
#ifdef STAGE_05B
    CHECK(!reg[INT_MASK_EXT]);
#endif
}

static void drain(void)
{
    for (int i = 0; i < 8; ++i) {
        if (!p.napi.scheduled && asserted()) CHECK(irq() == IRQ_HANDLED);
        if (!p.napi.scheduled) break;
        CHECK(mv643xx_eth_poll(&p.napi, 64) < 64);
    }
    ready();
}

static void budget_zero(void)
{
    unsigned w = writes, r = reads, s = schedules, c = completes;
    bool scheduled = p.napi.scheduled, missed = p.napi.missed;
    unsigned before = served;
    CHECK(!mv643xx_eth_poll(&p.napi, 0));
    CHECK(w == writes && r == reads && s == schedules && c == completes);
    CHECK(scheduled == p.napi.scheduled && missed == p.napi.missed);
    CHECK(served == (before | (sent & TX)));
}

// Count repeated entries from the same unresolved level, bounded independently
// of the poll. Only ETH04 should leave the independent EXT line asserted.
static void probe(bool second)
{
    int repeats = 0;
    for (int i = 0; i < 7 && asserted(); ++i) {
        shared();
        ++repeats;
    }
#ifdef STAGE_04
    CHECK(repeats == (independent && (sent & (TX | LINK | PHY)) ? 7 : 0));
#else
    CHECK(!repeats);
#endif
    if (repeats) {
        if (second) ++late_storms;
        else ++initial_storms;
    }
}

static void first(unsigned ev)
{
    inject(ev);
    CHECK(asserted() && irq() == IRQ_HANDLED);
    masked();
}

static void primary(void)
{
    start("idle");
    for (int i = 0; i < 8; ++i) shared();
    budget_zero();
    CHECK(!schedules && !completes && !asserted());

    for (unsigned ev = 1; ev <= ALL; ++ev) {
        start("initial event");
        first(ev);
        probe(false);
        shared();
        CHECK(schedules == 1);
#ifdef STAGE_05A
        CHECK(!reg[INT_CAUSE] && !reg[INT_CAUSE_EXT]);
#elif defined(STAGE_05B)
        CHECK(!!reg[INT_CAUSE_EXT] == !!(ev & (TX | LINK | PHY)));
        if (suppress) CHECK(!(cause() & INT_EXT));
#endif
        CHECK(mv643xx_eth_poll(&p.napi, 64) == !!(ev & RX));
        // A later IRQ after rearm must not hide a missed first collection.
        CHECK(served == ev && completes == 1);
        ready();

        start("zero budget before collection");
        first(ev);
        budget_zero();
        CHECK(mv643xx_eth_poll(&p.napi, 64) == !!(ev & RX));
        ready();
    }
}

static void while_masked(void)
{
    start("shared IRQ with masked RX");
    oom_timer_wrapper(&p.rx_oom);
    masked();
    inject(RX | END);
    shared();
    drain();

    for (unsigned ev = TX; ev <= PHY; ev <<= 1) {
        start("new EXT during masked interval");
        first(RX);
        inject(ev);
        if (asserted()) {
#ifdef STAGE_04
            shared();
#else
            CHECK(irq() == IRQ_HANDLED);
#endif
        }
        probe(true);
        CHECK(mv643xx_eth_poll(&p.napi, 64) == 1);
        CHECK(served == sent);
        drain();
    }
    start("timer during active poll ownership");
    first(TX | PHY);
    oom_timer_wrapper(&p.rx_oom);
    CHECK(p.napi.missed);
    CHECK(!mv643xx_eth_poll(&p.napi, 64));
    masked();
    drain();
}

static void rearm(void)
{
    for (unsigned ev = RX; ev <= PHY; ev <<= 1) {
        for (enum point pt = DURING_COMPLETE; pt <= AFTER_ACK; ++pt) {
#ifndef STAGE_05B
            if (pt == AFTER_EXT) continue;
#endif
            start("event during ACK or rearm");
            hook = pt;
            late = ev;
            first(ev == RX ? TX : RX);
            CHECK(mv643xx_eth_poll(&p.napi, 64) < 64);
            CHECK(hook == NEVER);
            drain();
        }
    }
    for (enum completion how = REFUSE; how <= TIMER_WINS; ++how) {
        start("completion refused or rescheduled");
        first(RX | TX);
        action = how;
        CHECK(mv643xx_eth_poll(&p.napi, 64) == 1);
        masked();
        inject(END);
        drain();
    }

    start("exact budget");
    first(RX);
    CHECK(mv643xx_eth_poll(&p.napi, 1) == 1);
    CHECK(!completes);
    masked();
    inject(END);
    drain();
}

static void shutdown_cases(void)
{
    start("stop during completion");
    first(RX);
    action = STOP_WINS;
    CHECK(mv643xx_eth_poll(&p.napi, 64) == 1);
    CHECK(!p.port_up && !reg[INT_MASK] && !reg[INT_MASK_EXT]);
    inject(TX | LINK);
    CHECK(!asserted());
    shared();

    start("real stop and reopen");
    inject(ALL);
    CHECK(mv643xx_eth_stop(&dev) == 0);
    CHECK(!p.port_up && !asserted() && !reg[INT_MASK] && !reg[INT_MASK_EXT]);
    for (int i = 0; i < 8; ++i) shared();
    oom_timer_wrapper(&p.rx_oom);
    CHECK(!schedules);
    // Stopping deliberately invalidates work belonging to the old rings.
    sent = served = 0;
    CHECK(mv643xx_eth_open(&dev) == 0);
    ready();
    first(ALL);
    drain();
}

// Adversarial observation, separate from the enabled event assertions.
// A raw bit outside the driver's configured set must never be acknowledged
// here. Observe how the synthetic summary behaves with this bit held.
static void outside_mask(void)
{
    start("unselected EXT bit");
    const u32 bit = BIT(15);
    CHECK(!(reg[INT_MASK_EXT] & bit));
    reg[INT_CAUSE_EXT] = bit;
    int entries = 0, handled = 0;
    for (int i = 0; i < 8 && asserted(); i++) {
        ++entries;
        if (irq() == IRQ_HANDLED) {
            ++handled;
            CHECK(p.napi.scheduled && !mv643xx_eth_poll(&p.napi, 64));
        }
        CHECK(reg[INT_CAUSE_EXT] == bit);
    }
    if (!asserted()) shared();
    printf(" outside_mask_entries=%d outside_mask_handled=%d\n", entries, handled);
}

int main(void)
{
    for (int mode = 0; mode < 4; ++mode) {
        independent = mode & 1;
        suppress = mode & 2;
        tests = initial_storms = late_storms = 0;
        primary();
        while_masked();
        rearm();
        shutdown_cases();
        printf("line=%s summary=%s cases=%u repeated_initial=%d repeated_late=%d",
               independent ? "main+ext" : "main", suppress ? "masked" : "raw",
               tests, initial_storms, late_storms);
        outside_mask();
    }
    return 0;
}
