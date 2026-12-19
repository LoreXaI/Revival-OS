/* Tick-based hypotheses for MAC and parent IRQ propagation. */
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef uint8_t u8;
typedef uint32_t u32;
typedef uint64_t u64;
typedef bool spinlock_t;
typedef enum { IRQ_NONE, IRQ_HANDLED } irqreturn_t;
struct net_device { int unused; };
struct mib_counters { int unused; };
struct work_struct { int unused; };
struct timer_list { unsigned due; };
struct napi_struct { bool scheduled, missed; };
struct tx_queue { int unused; };
struct rx_queue { int rx_ring_size, rx_desc_count; };

#define __iomem
#include "defs.h"

static struct mv643xx_eth_private port;
static struct net_device dev;

#define BIT(i) (1u << (i))
#define GENMASK(h,l) ((BIT(h) | (BIT(h)-1)) & ~(BIT(l)-1))
#define unlikely(x) (x)
#define likely(x) (x)
#define min(x,y) ((x)<(y)?(x):(y))
#define __ffs(x) __builtin_ctz(x)
#define fls(x) (32 - __builtin_clz(x))
#define READ_ONCE(x) (x)
#define netdev_priv(d) ((void)(d), &port)
#define container_of(n,t,m) (assert((n) == &port.m), &port)
#define spin_lock_irqsave(l,f) do { assert(!*(l)); *(l)=true; (f)=0; } while (0)
#define spin_unlock_irqrestore(l,f) do { assert(*(l) && !(f)); *(l)=false; } while (0)
#define rcu_read_lock() ((void)0)
#define rcu_read_unlock() ((void)0)
#define HZ 100
#define jiffies clock_tick
#define mod_timer(t,x) ((t)->due=(x))
#define del_timer(t) ((t)->due=0)
#define timer_pending(t) ((t)->due)
#define napi_is_scheduled(n) ((n)->scheduled)
#define txq_maybe_wake(q) ((void)0)
#define BUG() abort()

enum bank { MAIN, EXT, BANKS };
enum event { RX=1, TX=2, LINK=4 };
enum drain { PORT_READBACK, BANK_READBACK, NO_DRAIN };
enum rearm { NO_LATE, ON_COMPLETE, ON_EXT_REARM, ON_MAIN_REARM, ON_SHARED_PROBE };
enum core_case { CORE_NORMAL, CORE_MASKED, CORE_NEW_CAUSE, CORE_DISABLED,
                 CORE_NO_ACTION, CORE_DISABLED_IN_ACTION, CORE_ONESHOT_IN_ACTION,
                 CORE_NAPI_MISSED };
enum observed_cause { NO_RAW, FOREIGN_RAW, OWNED_SEEN, OWNED_UNSEEN, CAUSE_CLASSES };
enum { LIMIT=128, POST_SLOTS=LIMIT, NAPI_WAIT=5 };
#define KNOWN_EXT (INT_EXT_LINK_PHY | INT_EXT_TX)
#define FOREIGN_BIT BIT(15)

static struct profile {
    unsigned mask_lag[BANKS], line_lag, orion_lag;
    enum drain readback;
    bool independent_ext, masked_summary, hide_raw_ext;
} config;

static struct measurement {
    unsigned entries, handled, none, unhandled, shared, polls;
    unsigned polls_with_work, rx_done, tx_done, link_done;
    unsigned stale_mac, stale_orion, masked_mac;
    unsigned late_injected;
    unsigned orion_exceptions, eth_selected, eth_masked_in_snapshot, other_selected;
    unsigned core_rearms, rearms_pending, rearms_pending_after_none;
    unsigned none_causes[2][CAUSE_CLASSES]; /* index 1 is claimed by shared peer */
    unsigned handled_no_owned_read, acked_in_irq;
    unsigned completion_refused, mac_main_rearms_after_refusal;
} counts;

static struct mask {
    unsigned head, tail;
    u32 visible, written;
    struct posted { unsigned due; u32 value; } queued[POST_SLOTS];
} mask[BANKS];

static struct levels {
    bool wanted, mac, pending;
    unsigned mac_release, parent_release;
} line;

static unsigned clock_tick, poll_due, foreign_until;
static unsigned sent, served;
static enum rearm late_phase;
static unsigned late_event;
static bool completing, foreign_preserved;
static bool force_missed, completion_refused;
static u32 raw[BANKS];
static struct irq_observation {
    bool in_action, seen_owned, acked;
} observed;

static void inject(unsigned ev)
{
    assert(!(sent & ev));
    sent |= ev;
    if (ev & RX) raw[MAIN] |= INT_RX_0;
    if (ev & TX) raw[EXT] |= 1;
    if (ev & LINK) raw[EXT] |= BIT(16);
}

static u32 main_cause(void)
{
    u32 summary = raw[EXT];
    if (config.masked_summary)
        summary &= mask[EXT].visible;
    return raw[MAIN] | (summary ? INT_EXT : 0);
}

static bool propagate(bool input, bool output, unsigned lag,
                      unsigned *release)
{
    if (input) {
        *release = 0;
        return true;
    }
    if (!output)
        return false;
    if (!*release)
        *release = clock_tick + lag;
    return clock_tick < *release;
}

static void settle(void)
{
    for (unsigned bank=0; bank<BANKS; ++bank) {
        struct mask *m = &mask[bank];

        while (m->head < m->tail && m->queued[m->head].due <= clock_tick)
            m->visible = m->queued[m->head++].value;
    }
    if (foreign_until && clock_tick >= foreign_until) {
        assert(raw[EXT] & FOREIGN_BIT);
        raw[EXT] &= ~FOREIGN_BIT;
        foreign_until = 0;
    }
    line.wanted = !!(main_cause() & mask[MAIN].visible) ||
                  (config.independent_ext && (raw[EXT] & mask[EXT].visible));
    line.mac = propagate(line.wanted, line.mac, config.line_lag, &line.mac_release);
    line.pending = propagate(line.mac, line.pending, config.orion_lag,
                             &line.parent_release);
}

static void tick(void)
{
    /* A large invariant bound also catches an unexpected non-returning poll. */
    assert(++clock_tick < 4096);
    settle();
}

static enum bank mask_bank(unsigned addr)
{
    assert(addr == INT_MASK || addr == INT_MASK_EXT);
    return addr == INT_MASK ? MAIN : EXT;
}

static void drain_mask(enum bank bank)
{
    struct mask *m = &mask[bank];

    m->head = m->tail;
    m->visible = m->written;
}

static u32 rd(unsigned addr)
{
    tick();
    if (addr == INT_MASK || addr == INT_MASK_EXT) {
        enum bank bank = mask_bank(addr);

        if (config.readback == PORT_READBACK) {
            drain_mask(MAIN);
            drain_mask(EXT);
        } else if (config.readback == BANK_READBACK) {
            drain_mask(bank);
        }
        settle();
        /* Software can read the stored value before it reaches the MAC gate. */
        return mask[bank].written;
    }

    if (addr == INT_CAUSE) {
        u32 value = main_cause();

        observed.seen_owned |= observed.in_action && !!(value & port.int_mask & ~INT_EXT);
        return value;
    }
    if (addr == INT_CAUSE_EXT) {
        u32 value = config.hide_raw_ext ? raw[EXT] & mask[EXT].visible : raw[EXT];

        observed.seen_owned |= observed.in_action && !!(value & KNOWN_EXT);
        return value;
    }
    assert(addr == TXQ_COMMAND);
    return 0;
}

static void inject_late(enum rearm point)
{
    if (late_phase != point || !completing)
        return;
    inject(late_event);
    ++counts.late_injected;
    late_phase = NO_LATE;
}

static void wr(unsigned addr, u32 value)
{
    tick();
    if (addr == INT_MASK || addr == INT_MASK_EXT) {
        enum bank bank = mask_bank(addr);
        struct mask *m = &mask[bank];

        assert(m->tail < POST_SLOTS);
        m->written = value;
        m->queued[m->tail++] = (struct posted) {
            .due=clock_tick + config.mask_lag[bank], .value=value,
        };
        counts.mac_main_rearms_after_refusal += bank == MAIN && value && completing && completion_refused;
        if (value)
            inject_late(bank == MAIN ? ON_MAIN_REARM : ON_EXT_REARM);
    } else {
        /* ACK reaches the raw register immediately in this model. */
        assert(addr == INT_CAUSE || addr == INT_CAUSE_EXT);
        if (addr == INT_CAUSE_EXT && !(value & FOREIGN_BIT))
            foreign_preserved = false;
        enum bank bank = addr == INT_CAUSE ? MAIN : EXT;
        observed.acked |= observed.in_action && !!(raw[bank] & ~value);
        raw[bank] &= value;
    }
    settle();
}

#define rdlp(mp,a) rd(a)
#define wrlp(mp,a,v) wr(a,v)

static void napi_schedule(struct napi_struct *n)
{
    if (n->scheduled)
        n->missed = true;
    else
        poll_due = clock_tick + NAPI_WAIT;
    n->scheduled = true;
}

static bool napi_complete_done(struct napi_struct *n, int done)
{
    assert(n->scheduled);
    completing = true;
    if (force_missed) {
        n->missed = true;
        force_missed = false;
    }
    inject_late(ON_COMPLETE);
    completion_refused = n->missed;
    if (completion_refused) {
        ++counts.completion_refused;
        n->missed = false;
        return false;
    }
    n->scheduled = false;
    return true;
}

static int txq_reclaim(struct tx_queue *q, int budget, int force)
{
    assert(q == port.txq && budget > 0 && !force);
    port.work_tx = 0;
    if (!(sent & TX) || (served & TX))
        return 0;
    served |= TX;
    ++counts.tx_done;
    return 1;
}

static void txq_kick(struct tx_queue *q)
{
    assert(q == port.txq);
    port.work_tx_end = 0;
}

static void handle_link_event(struct mv643xx_eth_private *mp)
{
    if (!(sent & LINK) || (served & LINK))
        return;
    served |= LINK;
    ++counts.link_done;
}

static int rxq_process(struct rx_queue *q, int budget)
{
    assert(q == port.rxq && budget > 0);
    port.work_rx = 0;
    if (!(sent & RX) || (served & RX))
        return 0;
    served |= RX;
    ++counts.rx_done;
    return 1;
}

static int rxq_refill(struct rx_queue *q, int budget)
{
    port.work_rx_refill = 0;
    return 0;
}

#include "driver.h"

/* Kernel primitives used by the extracted Orion and IRQ-core functions. */
enum { ETH_IRQ=11, OTHER_IRQ=12 };
#define ETH_BIT BIT(ETH_IRQ)
#define OTHER_BIT BIT(OTHER_IRQ)
enum { IRQS_REPLAY=BIT(0), IRQS_WAITING=BIT(1), IRQS_PENDING=BIT(2),
       IRQS_POLL_INPROGRESS=BIT(3), IRQD_IRQ_INPROGRESS=BIT(0), IRQD_WAKEUP_ARMED=BIT(1) };

struct irq_data;
struct irq_chip {
    void (*irq_mask_ack)(struct irq_data *), (*irq_mask)(struct irq_data *);
    void (*irq_ack)(struct irq_data *), (*irq_unmask)(struct irq_data *);
};
struct irq_data {
    struct irq_chip *chip;
    u32 mask;
    unsigned state;
    bool masked, disabled;
};
struct irq_desc {
    struct irq_data irq_data;
    bool lock, action, threads_oneshot;
    unsigned istate, entries;
};
struct irq_chip_generic { void *reg_base; unsigned irq_base; u32 mask_cache; };
struct irq_chip_type { struct { unsigned mask; } regs; u32 *mask_cache; };
struct irq_domain_chip_generic { unsigned num_chips; };
struct irq_domain { struct irq_domain_chip_generic *gc; };
struct pt_regs { int unused; };

static struct irq_chip_generic gc = { .reg_base=&gc };
static struct irq_chip_type ct = { .regs.mask=4, .mask_cache=&gc.mask_cache };
static struct irq_domain_chip_generic domain_chips = { .num_chips=1 };
static struct irq_domain domain = { .gc=&domain_chips };
static struct irq_desc desc;
static enum core_case core_control;
static u32 orion_mask;
static bool peer_pending, other_pending;
static irqreturn_t last_ret;

#define __exception_irq_entry
#define __fls(x) (fls(x) - 1)
#define raw_spin_lock(l) do { assert(!*(l)); *(l)=true; } while (0)
#define raw_spin_unlock(l) do { assert(*(l)); *(l)=false; } while (0)
#define irq_gc_lock(g) ((void)(g))
#define irq_gc_unlock(g) ((void)(g))
#define irq_state_set_masked(d) ((d)->irq_data.masked=true)
#define irq_state_clr_masked(d) ((d)->irq_data.masked=false)
#define irqd_irq_masked(d) ((d)->masked)
#define irqd_irq_disabled(d) ((d)->disabled)
#define irqd_has_set(d,m) ((d)->state & (m))
#define irqd_set(d,m) ((d)->state |= (m))
#define irqd_clear(d,m) ((d)->state &= ~(m))
#define irq_pm_check_wakeup(d) ((void)(d), false)
#define irq_wait_for_poll(d) ((void)(d), false)
#define kstat_incr_irqs_this_cpu(d) (++(d)->entries)

static struct irq_chip_generic *irq_data_get_irq_chip_data(struct irq_data *d) { return &gc; }
static struct irq_chip_type *irq_data_get_chip_type(struct irq_data *d) { return &ct; }

static u32 orion_cause(void)
{
    return (line.pending || peer_pending ? ETH_BIT : 0) | (other_pending ? OTHER_BIT : 0);
}

static void irq_reg_writel(struct irq_chip_generic *chip, u32 value, unsigned offset)
{
    assert(chip == &gc && offset == ct.regs.mask);
    if (!(orion_mask & ETH_BIT) && (value & ETH_BIT) && desc.entries) {
        ++counts.core_rearms;
        counts.rearms_pending += !!(orion_cause() & ETH_BIT);
        counts.rearms_pending_after_none += last_ret == IRQ_NONE && !!(orion_cause() & ETH_BIT);
    }
    /* No ORION_IRQ_CAUSE write on the main domain. Hardware MASK visibility
     * is immediate in this fixture and independent from both MAC gates.
     */
    orion_mask = value;
}

static struct irq_chip_generic *irq_get_domain_generic_chip(struct irq_domain *d, unsigned base)
{
    assert(d == &domain && base == 0);
    return &gc;
}

static u32 readl_relaxed(void *addr)
{
    assert(addr == gc.reg_base); /* ORION_IRQ_CAUSE has offset zero */
    u32 cause = orion_cause();
    counts.eth_masked_in_snapshot += !!(cause & ETH_BIT) && !(gc.mask_cache & ETH_BIT);
    return cause;
}

static void generic_handle_domain_irq(struct irq_domain *d, unsigned irq);
void mask_irq(struct irq_desc *d);

static irqreturn_t handle_irq_event_percpu(struct irq_desc *d)
{
    assert(d == &desc && !d->lock && d->irq_data.masked && (d->irq_data.state & IRQD_IRQ_INPROGRESS));
    assert(!(orion_mask & ETH_BIT) && !(gc.mask_cache & ETH_BIT));
    bool peer = peer_pending;
    bool raw_present = raw[MAIN] || raw[EXT];
    bool raw_owned = (raw[MAIN] & port.int_mask) || (raw[EXT] & KNOWN_EXT);

    ++counts.entries;
    counts.shared += peer;
    counts.stale_mac += line.mac && !line.wanted;
    counts.stale_orion += line.pending && !line.mac;
    counts.masked_mac += line.mac && !mask[MAIN].visible && !mask[EXT].visible;

    observed = (struct irq_observation){ .in_action=true };
    irqreturn_t result = mv643xx_eth_irq(ETH_IRQ, &dev);
    observed.in_action = false;

    if (result == IRQ_NONE) {
        enum observed_cause kind = !raw_present ? NO_RAW : !raw_owned ? FOREIGN_RAW :
                                   observed.seen_owned ? OWNED_SEEN : OWNED_UNSEEN;

        ++counts.none;
        ++counts.none_causes[peer][kind];
    } else {
        ++counts.handled;
        counts.handled_no_owned_read += !observed.seen_owned;
    }
    counts.acked_in_irq += observed.acked;
    counts.unhandled += result == IRQ_NONE && !peer;
    peer_pending = false; /* the peer's action clears its own source */
    if (core_control == CORE_DISABLED_IN_ACTION)
        d->irq_data.disabled = true;
    if (core_control == CORE_ONESHOT_IN_ACTION)
        d->threads_oneshot = true;
    last_ret = result | (peer ? IRQ_HANDLED : IRQ_NONE);
    return last_ret;
}

#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wsign-compare"
#include "core.h"
#pragma GCC diagnostic pop

static struct irq_chip orion_chip = { .irq_mask=irq_gc_mask_clr_bit, .irq_unmask=irq_gc_mask_set_bit };

static void generic_handle_domain_irq(struct irq_domain *d, unsigned irq)
{
    assert(d == &domain);
    if (irq == ETH_IRQ) {
        ++counts.eth_selected;
        handle_level_irq(&desc);
    } else {
        assert(irq == OTHER_IRQ && other_pending);
        ++counts.other_selected;
        other_pending = false;
        if (core_control == CORE_NEW_CAUSE) {
            inject(RX);
            settle();
        }
    }
}

static void dispatch(bool peer)
{
    peer_pending |= peer;
    if (!(orion_cause() & orion_mask))
        return;
    ++counts.orion_exceptions;
    orion_irq_domain = &domain;
    orion_handle_irq(NULL);
}

static void run_core(const char *profile, const char *scenario, unsigned first,
                     enum rearm when, unsigned late, unsigned peer_at, bool foreign,
                     enum core_case control)
{
    memset(&counts, 0, sizeof counts);
    memset(&line, 0, sizeof line);
    memset(mask, 0, sizeof mask);
    memset(raw, 0, sizeof raw);
    port = (struct mv643xx_eth_private) {
        .rxq_count=1, .txq_count=1,
        .int_mask=INT_EXT | INT_RX_0 | INT_TX_END_0,
#ifndef STAGE_R4
        .port_up=true,
#endif
    };
    mask[MAIN].visible = mask[MAIN].written = port.int_mask;
    mask[EXT].visible = mask[EXT].written = KNOWN_EXT;
    clock_tick = poll_due = sent = served = 0;
    late_phase = when;
    late_event = late;
    completing = false;
    completion_refused = false;
    force_missed = control == CORE_NAPI_MISSED;
    foreign_preserved = true;
    foreign_until = foreign ? 24 : 0;
    if (foreign)
        raw[EXT] |= FOREIGN_BIT;

    core_control = control;
    desc = (struct irq_desc) {
        .irq_data={ .chip=&orion_chip, .mask=ETH_BIT, .disabled=control == CORE_DISABLED,
                    .masked=control == CORE_MASKED },
        .action=control != CORE_NO_ACTION,
    };
    orion_mask = gc.mask_cache = OTHER_BIT | (desc.irq_data.masked ? 0 : ETH_BIT);
    last_ret = IRQ_NONE;
    observed = (struct irq_observation){};
    other_pending = control == CORE_MASKED || control == CORE_NEW_CAUSE;
    peer_pending = false;

    inject(first);
    for (unsigned step=0; step < LIMIT && clock_tick < LIMIT; ++step) {
        tick();
        if (control == CORE_MASKED && step == 4)
            unmask_irq(&desc);
        if (late_phase == ON_SHARED_PROBE && step == peer_at) {
            assert(port.napi.scheduled && !mask[MAIN].visible);
            inject(late_event);
            late_phase = NO_LATE;
            ++counts.late_injected;
            settle();
        }
        dispatch(peer_at && step == peer_at);
        if (port.napi.scheduled && clock_tick >= poll_due) {
            unsigned before = served;
            ++counts.polls;
            completing = false;
            (void)mv643xx_eth_poll(&port.napi, 64);
            completing = false;
            counts.polls_with_work += served != before;
            if (port.napi.scheduled)
                poll_due = clock_tick + NAPI_WAIT;
        }
    }

    assert(counts.entries == counts.handled + counts.none);
    assert(counts.entries == desc.entries && orion_mask == gc.mask_cache);
    assert(foreign_preserved);
    printf("%s,%s,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u",
           profile, scenario, config.mask_lag[MAIN], config.mask_lag[EXT],
           config.line_lag, config.orion_lag, config.readback,
           config.independent_ext, config.masked_summary, config.hide_raw_ext,
           counts.entries, counts.none, counts.handled, counts.unhandled, counts.shared,
           counts.polls, counts.polls_with_work, counts.rx_done, counts.tx_done,
           counts.link_done, first | late | (control == CORE_NEW_CAUSE ? RX : 0), served,
           counts.stale_mac, counts.stale_orion,
           counts.masked_mac, counts.late_injected, raw[MAIN], raw[EXT], line.pending,
           clock_tick);
    printf(",%u,%u,%u,%u,%u,%u,%u,%u,%u", counts.orion_exceptions, counts.eth_selected,
           counts.eth_masked_in_snapshot, counts.other_selected, counts.core_rearms,
           counts.rearms_pending, counts.rearms_pending_after_none, !!(orion_mask & ETH_BIT),
           !!(desc.istate & IRQS_PENDING));
    for (unsigned peer=0; peer<2; ++peer)
        for (enum observed_cause kind=0; kind<CAUSE_CLASSES; ++kind)
            printf(",%u", counts.none_causes[peer][kind]);
    printf(",%u,%u,%u,%u\n", counts.handled_no_owned_read, counts.acked_in_irq,
           counts.completion_refused, counts.mac_main_rearms_after_refusal);
}

static void run(const char *profile, const char *scenario, unsigned first,
                enum rearm when, unsigned late, unsigned peer_at, bool foreign)
{
    run_core(profile, scenario, first, when, late, peer_at, foreign, CORE_NORMAL);
}

static void scenarios(const char *profile)
{
    run(profile, "rx", RX, NO_LATE, 0, 0, false);
    run(profile, "tx", TX, NO_LATE, 0, 0, false);
    run(profile, "rx-tx", RX|TX, NO_LATE, 0, 0, false);
    run(profile, "link", LINK, NO_LATE, 0, 0, false);
    run(profile, "rx-new-tx-at-complete", RX, ON_COMPLETE, TX, 0, false);
    run(profile, "tx-new-rx-at-main-rearm", TX, ON_MAIN_REARM, RX, 0, false);
#ifdef STAGE_05B
    run(profile, "rx-new-tx-at-ext-rearm", RX, ON_EXT_REARM, TX, 0, false);
#endif
    run(profile, "shared-idle", 0, NO_LATE, 0, 1, false);
    run(profile, "shared-rx-in-flight", RX, NO_LATE, 0, 1, false);
    run(profile, "foreign-ext-summary", 0, NO_LATE, 0, 0, true);
}

int main(void)
{
    config = (struct profile){ .independent_ext=true, .masked_summary=true };
    scenarios("ideal");
    run("claim-control", "shared-rx-while-main-masked", TX, ON_SHARED_PROBE, RX, 1, false);
    config.masked_summary = false;
    run("claim-control", "foreign-ext-summary", 0, NO_LATE, 0, 0, true);
    config.masked_summary = true;

    run_core("core-control", "orion-mask-excludes-cause", RX, NO_LATE, 0, 0, false, CORE_MASKED);
    run_core("core-control", "new-cause-after-snapshot", 0, NO_LATE, 0, 0, false, CORE_NEW_CAUSE);
    run_core("core-control", "disabled-at-entry", RX, NO_LATE, 0, 0, false, CORE_DISABLED);
    run_core("core-control", "no-action-at-entry", RX, NO_LATE, 0, 0, false, CORE_NO_ACTION);
    run_core("core-control", "disabled-after-action", RX, NO_LATE, 0, 0, false, CORE_DISABLED_IN_ACTION);
    run_core("core-control", "oneshot-active-after-action", RX, NO_LATE, 0, 0, false, CORE_ONESHOT_IN_ACTION);
    run_core("napi-control", "missed-completion-refused", RX, NO_LATE, 0, 0, false, CORE_NAPI_MISSED);

    config.hide_raw_ext = true;
    run("hidden-raw-control", "tx", TX, NO_LATE, 0, 0, false);

    config.hide_raw_ext = false;
    config.line_lag = 7;
    run("mac-delay-control", "rx", RX, NO_LATE, 0, 0, false);

    config.line_lag = 0;
    config.orion_lag = 7;
    run("orion-delay-control", "rx", RX, NO_LATE, 0, 0, false);

    config = (struct profile){ .mask_lag={0,10}, .readback=BANK_READBACK,
                               .independent_ext=true, .masked_summary=true };
    run("split-bank-control", "tx", TX, NO_LATE, 0, 0, false);

    /* Each axis varies independently; ticks are ordinal, not hardware times. */
    for (unsigned bits=0; bits<64; ++bits) {
        config = (struct profile) {
            .mask_lag={bits&1 ? 7 : 0, bits&2 ? 11 : 0},
            .line_lag=bits&4 ? 5 : 0, .orion_lag=bits&8 ? 7 : 0,
            .independent_ext=!!(bits&16), .masked_summary=!!(bits&32),
        };
        for (enum drain how=PORT_READBACK; how<=NO_DRAIN; ++how) {
            config.readback = how;
            scenarios("sweep");
        }
    }
    return 0;
}
