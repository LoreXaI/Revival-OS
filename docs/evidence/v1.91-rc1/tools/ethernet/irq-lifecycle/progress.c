/* Extended, bounded observation using propagation.c's model and driver paths. */
#include <stdbool.h>
static bool drop_late;
#include "fixture.h"

enum { HORIZON=768, STABLE=64, FOREIGN_RELEASE=512 };
struct summary {
    unsigned cases, first, late, served, max_settle;
    unsigned max_entries, max_none, max_empty, max_poll_ticks;
    unsigned repeated_entries, repeated_empty, late_on_refusal, rearm_after_refusal;
};

static unsigned max_value(unsigned x, unsigned y)
{
    return x > y ? x : y;
}

static unsigned service(void)
{
    return counts.rx_done + counts.tx_done + counts.link_done;
}

static bool idle(void)
{
    bool pending = port.work_tx || port.work_tx_end || port.work_link ||
                   port.work_rx || port.work_rx_refill;
#ifdef STAGE_05A
    pending |= port.irq_rx || port.irq_tx || port.irq_tx_end || port.irq_link;
#endif
    return !pending && !port.napi.scheduled && !port.napi.missed &&
           !raw[MAIN] && !raw[EXT] && !line.wanted && !line.mac && !line.pending &&
           !orion_cause() && !desc.irq_data.masked && (orion_mask & ETH_BIT) &&
           !(desc.istate & IRQS_PENDING) && !peer_pending && !other_pending &&
           mask[MAIN].head == mask[MAIN].tail && mask[EXT].head == mask[EXT].tail &&
           mask[MAIN].visible == port.int_mask && mask[EXT].visible == KNOWN_EXT;
}

static bool delivered(unsigned first, unsigned late)
{
    return counts.late_injected == !!late && sent == (first | late) && served == sent &&
           counts.rx_done == (unsigned)!!(first & RX) + !!(late & RX) &&
           counts.tx_done == (unsigned)!!(first & TX) + !!(late & TX) &&
           counts.link_done == (unsigned)!!(first & LINK) + !!(late & LINK);
}

enum verdict { QUIET, LOST, BLOCKED };

static enum verdict observe(struct summary *s, unsigned first, enum rearm when,
                            unsigned late, bool missed, bool foreign)
{
    reset(first, when, late, foreign, missed ? CORE_NAPI_MISSED : CORE_NORMAL);
    if (foreign)
        foreign_until = FOREIGN_RELEASE;

    unsigned entries = 0, none = 0, empty = 0, quiet_at = 0;
    bool repeated_entries = false, repeated_empty = false;
    while (clock_tick < HORIZON) {
        tick();
        unsigned old_entries = counts.entries;
        dispatch(false);
        if (counts.entries != old_entries) {
            assert(!quiet_at && counts.entries == old_entries + 1);
            ++entries;
            none = last_ret == IRQ_NONE ? none+1 : 0;
            s->max_entries = max_value(s->max_entries, entries);
            s->max_none = max_value(s->max_none, none);
            repeated_entries |= entries >= 2;
        }
        if (port.napi.scheduled && clock_tick >= poll_due) {
            assert(!quiet_at);
            unsigned before = service(), start = clock_tick, prior = counts.late_injected;
            ++counts.polls;
            completing = false;
            (void)mv643xx_eth_poll(&port.napi, 64);
            assert(completing); /* at most three tokens in this model */
            if (!completion_refused)
                inject_late(AFTER_REARM);
            if (prior != counts.late_injected && completion_refused)
                s->late_on_refusal++;
            completing = false;
            settle();
            s->max_poll_ticks = max_value(s->max_poll_ticks, clock_tick-start);
            if (service() == before) {
                ++empty;
                s->max_empty = max_value(s->max_empty, empty);
                repeated_empty |= empty >= 2;
            } else {
                ++counts.polls_with_work;
                entries = none = empty = 0;
            }
            if (port.napi.scheduled)
                poll_due = clock_tick + NAPI_WAIT;
        }

        if (idle()) {
            if (!quiet_at)
                quiet_at = clock_tick;
            if (clock_tick-quiet_at >= STABLE)
                break;
        } else {
            assert(!quiet_at);
        }
    }
    assert(counts.entries == counts.handled + counts.none);
    assert(counts.entries == desc.entries && orion_mask == gc.mask_cache);
    assert(foreign_preserved && counts.late_injected == !!late);
    assert(!missed || counts.completion_refused);
    s->cases++;
    s->first += __builtin_popcount(first);
    s->late += __builtin_popcount(late);
    s->served += service();
    s->max_settle = max_value(s->max_settle, quiet_at);
    s->repeated_entries += repeated_entries;
    s->repeated_empty += repeated_empty;
    s->rearm_after_refusal += counts.mac_main_rearms_after_refusal;
    if (!quiet_at || clock_tick-quiet_at < STABLE)
        return BLOCKED;
    return delivered(first, late) ? QUIET : LOST;
}

static void report(const struct summary *s, const char *profile, const char *phase,
                   bool missed, const char *verdict)
{
    printf("%s,%s,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%s\n",
           profile, phase, missed, HORIZON, STABLE, s->cases, s->first, s->late, s->served,
           s->max_settle, s->max_entries, s->max_none, s->max_empty, s->max_poll_ticks,
           s->repeated_entries, s->repeated_empty, s->late_on_refusal,
           s->rearm_after_refusal, verdict);
}

static void sweep(enum rearm when, const char *phase, bool missed)
{
    struct summary s = {};
    for (unsigned bits=0; bits<64; ++bits) {
        config = (struct profile) {
            .mask_lag={bits&1 ? 7 : 0, bits&2 ? 11 : 0},
            .line_lag=bits&4 ? 5 : 0, .orion_lag=bits&8 ? 7 : 0,
            .independent_ext=!!(bits&16), .masked_summary=!!(bits&32),
        };
        for (enum drain how=PORT_READBACK; how<=NO_DRAIN; ++how) {
            config.readback = how;
            for (unsigned first=1; first<=7; ++first) {
                for (unsigned late=1; late<=7; ++late) {
                    if (observe(&s, first, when, late, missed, false) != QUIET) {
                        fprintf(stderr, "progress failed phase=%s missed=%u bits=%u drain=%u first=%u late=%u\n",
                                phase, missed, bits, how, first, late);
                        abort();
                    }
                }
            }
        }
    }
    assert(s.first + s.late == s.served);
    assert(!s.repeated_empty);
    if (missed && when == ON_COMPLETE)
        assert(s.late_on_refusal == s.cases);
#ifndef STAGE_R4
    assert(!s.rearm_after_refusal);
#endif
    report(&s, "sweep", phase, missed, "delivered-quiet");
}

int main(void)
{
    for (unsigned missed=0; missed<2; ++missed) {
        sweep(ON_COMPLETE, "complete", missed);
        sweep(ON_MAIN_REARM, "main", missed);
#ifdef STAGE_05B
        sweep(ON_EXT_REARM, "ext", missed);
#endif
        sweep(AFTER_REARM, "after-poll", missed);
    }

    struct summary s = {};
    config = (struct profile){ .independent_ext=true, .masked_summary=true };
    drop_late = true;
    assert(observe(&s, RX, ON_MAIN_REARM, TX, false, false) == LOST);
    assert(s.served == 1 && s.max_settle);
    report(&s, "lost-token", "main", false, "quiet-but-missing");
    drop_late = false;

    s = (struct summary){};
    config.hide_raw_ext = true;
    enum verdict hidden = observe(&s, TX, NO_LATE, 0, false, false);
#ifdef STAGE_05B
    assert(hidden == BLOCKED && raw[EXT] == 1 && !s.served &&
           s.max_empty >= 2 && s.max_entries >= 2 && counts.entries == counts.handled);
    report(&s, "hidden-ext", "none", false, "pending-no-service");
#else
    assert(hidden == QUIET && s.served == 1);
    report(&s, "hidden-ext", "none", false, "delivered-quiet");
#endif
    s = (struct summary){};
    config.hide_raw_ext = config.masked_summary = false;
    assert(observe(&s, 0, NO_LATE, 0, false, true) == QUIET);
    assert(!s.served && s.max_settle >= FOREIGN_RELEASE);
#ifdef STAGE_R4
    assert(s.max_poll_ticks > FOREIGN_RELEASE/2 && counts.handled == 1);
    report(&s, "held-foreign", "none", false, "long-poll-until-release");
#else
    assert(s.max_none >= 2 && !counts.polls);
    report(&s, "held-foreign", "none", false, "repeated-none-until-release");
#endif
    return 0;
}
