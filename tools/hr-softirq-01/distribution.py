# SPDX-License-Identifier: GPL-2.0
"""Descriptive HR-SOFTIRQ-01 distributions for a complete lossless capture.

report(rows) accepts ordered (ns, pid, group, event, args) including all
boundaries. Check the header, mask and firmware pin before calling. Apply
separately per exposure. Absence of a record never proves a probe was enabled.
Times are ns on CLOCK_MONOTONIC, inclusive of interruptions and diagnostic cost.
There is no causal join between a MAC interrupt and a packet, poll or action.
"""
from bisect import bisect_right
from collections import Counter, defaultdict
from math import cos, hypot, sin, tau

import events

BIN = 8_000
TICK = 10_000_000
CAUSES = ('tx_end_mask', 'tx_completion_mask', 'rx_mask', 'link_phy_bits')
WORK = ('rx', 'refilled', 'tx_reclaimed', 'tx_forced', 'link_events', 'returned')
FLAGS = ('completed', 'credit_blocked', 'full_budget', 'oom')


def _stats(values):
    """Integer nearest-rank percentiles. Empty populations have no latency."""
    v = sorted(values)
    d = dict(n=len(v), total=sum(v))
    if v:
        d.update(min=v[0], max=v[-1])
        for p in (50, 95, 99):
            d['p'+str(p)] = v[(p*len(v)-1)//100]
    return d


def _hist(values, width):
    """Bins centered on k*width, ties at the upper boundary go right."""
    h = Counter(((x + width//2)//width)*width for x in values)
    peak = max(h.values(), default=0)
    return dict(bin_width=width, bins=sorted(h.items()),
                modes=sorted(k for k in h if h[k] == peak))


def _intervals(stamps):
    gaps = [b-a for a, b in zip(stamps, stamps[1:])]
    return dict(**_stats(gaps), **_hist(gaps, BIN),
                within_8us_of_192us=sum(abs(x-192_000) <= BIN for x in gaps))


def _rx(values):
    # Descriptors consumed, including erroneous frames. Not TCP segments.
    return dict(**_stats(values), **_hist(values, 1),
                exactly_16=values.count(16), within_1_of_16=sum(15 <= x <= 17 for x in values))


def _phase(stamps, bounds):
    """Only between fully observed ticks, never infer an electrical IRQ phase.

    The jiffies transition is bracketed by the two S8 records. Use the
    midpoint as an estimate, preserve the worst bracket width and report
    exclusions. R=1 is complete circular concentration, including n=1.
    """
    starts, ends = bounds
    phase = []
    overlap = edge = long_gap = 0
    for ns in stamps:
        i = bisect_right(starts, ns)-1
        if i >= 0 and ns <= ends[i]:
            overlap += 1
        elif i < 0 or i+1 == len(starts):
            edge += 1
        else:
            if starts[i+1] - starts[i] >= 2*TICK:
                long_gap += 1
                continue
            phase.append((ns - (starts[i]+ends[i])//2) % TICK)
    # Exact phase modulo the nominal period can wrap in a delayed tick.
    radians = [x*tau/TICK for x in phase]
    r = hypot(sum(map(cos, radians)), sum(map(sin, radians))) if phase else 0
    return dict(n=len(phase), overlap=overlap, outside=edge, long_tick_gap=long_gap,
                resultant=min(1., r/len(phase)) if phase else None,
                bins_100us=sorted(Counter(x//100_000 for x in phase).items()))


def _starts(stamps, bounds):
    return dict(n=len(stamps), gaps_ns=_intervals(stamps), phase_10ms=_phase(stamps, bounds))


def _polls(polls, bounds):
    return dict(starts=_starts([p['start_ns'] for p in polls], bounds),
                duration_ns=_stats(p['duration_ns'] for p in polls),
                flags={k: sum(p[k] for p in polls) for k in FLAGS},
                rx=_rx([p['rx'] for p in polls]),
                **{k: _stats(p[k] for p in polls) for k in WORK if k != 'rx'})


def _actions(actions, bounds, polls_enabled):
    d = dict(starts=_starts([a['start_ns'] for a in actions], bounds),
             duration_ns=_stats(a['duration_ns'] for a in actions),
             by_current_pid=dict(Counter(a['pid'] for a in actions)))
    if polls_enabled:
        counts = [a['poll_count'] for a in actions]
        d['poll_count'] = dict(**_stats(counts), **_hist(counts, 1))
        for k in (*WORK, 'duration_ns'):
            v = [sum(p[k] for p in a['polls']) for a in actions]
            d['poll_'+k] = _rx(v) if k == 'rx' else _stats(v)
    return d


def _irq(causes, bounds):
    # Poll timestamps are after acknowledgement; IRQ timestamps are entry.
    hardware = [c for c in causes if c['via_irq'] and c['hardirq']]
    by = {}
    for key in ('all', *CAUSES, 'tx_end_work_mask', 'irq_none'):
        by[key] = _starts([c['entry_ns'] for c in hardware if key == 'all' or c[key]], bounds)
    bits = defaultdict(list)
    for c in hardware:
        # Simultaneous in one collection, not an atomic sample of both registers.
        code = sum((1 << i) for i, key in enumerate(CAUSES) if c[key])
        # ETH-T0 v4 keeps empty EXT summaries separate from IRQ_NONE.
        if not code and not c['irq_none']:
            code = 16
        bits[code].append(c['entry_ns'])
    return dict(hardirq=by, by_combination={k: _starts(v, bounds) for k, v in bits.items()},
                non_hardirq_calls=sum(c['via_irq'] and not c['hardirq'] for c in causes),
                nonempty_poll=_starts([c['ns'] for c in causes if not c['via_irq']], bounds))


def _kick(rows):
    results = {}
    for kind in events.KICKS:
        starts = [(ns, d['start_ns']) for ns, d in rows if d['outcome'] == kind]
        times = [ns-start for ns, start in starts if start is not None]
        results[kind] = dict(calls=len(starts), no_start=len(starts)-len(times),
                             inclusive_ns=_stats(times))
    return results


def report(rows, *, lost=0):
    """Summarize S1, S7, S8 and S9, preserving interface and cause separation.

    If no S9 record exists, exposure-level poll coverage is unknown. A poll
    outside an S7 action may be netpoll or simply a missing vector probe.
    """
    rows = list(rows)
    ticks = events.ticks(rows, lost=lost)
    bounds = [t['start_ns'] for t in ticks], [t['end_ns'] for t in ticks]
    actions = events.net_rx_actions(rows, lost=lost)
    counts = events.nic_counts(rows, lost=lost)
    causes = defaultdict(list)
    kicks = defaultdict(list)
    polls = defaultdict(list)
    for item in events.irq_causes(rows, lost=lost):
        causes[item['ifindex']].append(item)
    for ns, _, g, e, args in rows:
        if (g, e) in ((1, 16), (9, 1)):
            d = events.decode(g, e, args)
            if g == 9:
                d['duration_ns'] = ns-d['start_ns']
                polls[d['ifindex']].append(d)
            else:
                kicks[d['ifindex']].append((ns, d))
    ports = {}
    for index, tally in counts.items():
        ports[index] = dict(counts=tally, poll=_polls(polls[index], bounds),
                            irq=_irq(causes[index], bounds), kicks=_kick(kicks[index]))
    return dict(ports=ports, observed_s9=bool(polls and any(polls.values())),
                net_rx=_actions(actions['actions'], bounds, any(polls.values())),
                outside_net_rx=len(actions['outside']),
                tick_update_ns=_stats(t['end_ns']-t['start_ns'] for t in ticks),
                tick_entry_gaps_ns=_intervals(bounds[0]))
