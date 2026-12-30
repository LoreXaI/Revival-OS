# SPDX-License-Identifier: GPL-2.0
"""Single-core S7 and RX84. The caller must attest the monitor at both edges.
Clock reads are local, gaps half-open. Exclude first block and partial cycles.
A scheduled span includes interrupts. Subtract the union of traced vectors and
periodic tick updates only. Remaining time is not exclusive task CPU.
"""
from bisect import bisect_left, bisect_right
from itertools import accumulate
from collections import Counter

import dispatch
import events

MS = 1_000_000
check = dispatch.check


def edges(rx):
    gaps = rx['gaps_ns']
    first = rx['elapsed_ns']-sum(gaps)
    check(0 < rx['first_ns'] <= first and len(gaps)+1 == 16*rx['mib']
          and all(v > 0 for v in gaps), 'RX84 coverage')
    return list(accumulate(gaps, initial=rx['start_mono_ns']+first))


def pairs(rx, period_ms=310, tolerance_ms=1):
    """Pairs of starts only within a single exposure. One gap can belong to two pairs."""
    times = edges(rx)
    ids = [i for i, g in enumerate(rx['gaps_ns']) if g > 2*MS]
    return [[i+1, j+1] for n, i in enumerate(ids) for j in ids[n+1:]
            if abs(times[j]-times[i]-period_ms*MS) <= tolerance_ms*MS]


def union(spans):
    result = []
    for a, b in sorted(spans):
        check(a <= b, 'span order')
        if result and result[-1][1] >= a:
            result[-1] = (result[-1][0], max(result[-1][1], b))
        else:
            result.append((a, b))
    return result


def intersections(left, right):
    """Both sequences must be ordered and disjoint within each sequence."""
    k = 0
    for a, b in left:
        while k < len(right) and right[k][1] <= a:
            k += 1
        j = k
        while j < len(right) and right[j][0] < b:
            x, y = right[j]
            yield max(a, x), min(b, y)
            j += 1


def report(h, rows, rx, tid, *, separate=None):
    check(tid > 0 and h['mask'] & 192 == 192, 'task/ticks required')
    d = dispatch.report(h, rows, rx)
    receiver = d['inferred_tid']
    check(receiver != tid, 'same task')
    marks = edges(rx)
    start, end = marks[0], marks[-1]
    # The UP switch chain was checked by dispatch.report.
    switches = [(t, a[1]) for t, _, g, e, a in rows if (g, e) == (7, 1)]
    ticks = events.ticks(rows)
    stamps = [v['start_ns'] for v in ticks]
    check(stamps and stamps[0] <= start and stamps[-1] >= end, 'tick coverage')
    segment = [(start, receiver, 0, 0, ())]
    segment.extend(row for row in rows if start < row[0] < end)
    segment.append((end, receiver, 0, 0, ()))
    away = events.scheduler(segment, receiver)['away_wake_resume_ns']
    ready = [(b, c) for a, b, c in away if c > b]
    blocked = [(a, b) for a, b, c in away if b > a]
    family = {tid}
    vectors, wakes, created = [], [], []
    for t, owner, g, e, a in rows:
        if g != 7:
            continue
        if e == 8:
            enter = t
        elif e == 9:
            vectors.append((enter, t))
        elif e == 2 and a[0] == tid and start <= t < end:
            wakes.append(t)
        elif e == 3:
            check(a[0] not in family, 'task reuse')
            if owner in family:
                family.add(a[0])
                created.append((t, owner == tid))
    irq = union(vectors+[(v['start_ns'], v['end_ns']) for v in ticks])
    timeline = [(a, b, p) for (a, p), (b, _) in zip(switches, switches[1:]) if b > start and a < end]
    monitor = [(a, b) for a, b, p in timeline if p == tid]
    sub = [(a, b) for a, b, p in timeline if p != tid and p in family]
    net = [(v['start_ns'], v['end_ns']) for v in events.net_rx_actions(rows)['actions']]
    overlaps = lambda parts: dispatch._overlap(marks, parts)
    task_ready = list(intersections(monitor, ready))
    streams = dict(current=overlaps(monitor), created_task=overlaps(sub),
                   interrupt=overlaps(intersections(monitor, irq)),
                   net_rx=overlaps(intersections(monitor, net)),
                   rx_ready=overlaps(task_ready),
                   rx_ready_interrupt=overlaps(intersections(task_ready, irq)),
                   rx_blocked=overlaps(intersections(monitor, blocked)))
    slow = {i for i, g in enumerate(rx['gaps_ns']) if g > 2*MS}
    on = {i for i, v in enumerate(streams['current']) if v}
    def summary(ids):
        out = {k+'_ns': sum(v[i] for i in ids) for k, v in streams.items()}
        check(out['current_ns'] == out['rx_ready_ns']+out['rx_blocked_ns'], 'overlap')
        return dict(n=len(ids), gap_ns=sum(rx['gaps_ns'][i] for i in ids),
                    excess_ns=sum(max(0, rx['gaps_ns'][i]-2*MS) for i in ids), **out)
    first = [a for a, _ in monitor]
    tick_ids = [bisect_right(stamps, t)-1 for t in wakes]
    wake_rows = []
    for t, idx in zip(wakes, tick_ids):
        i = bisect_right(marks, t)-1
        k = bisect_left(first, t)
        delay = first[k]-t if k < len(first) else None
        wake_rows.append(dict(block=i+1, tick=idx, tick_to_wake_ns=t-stamps[idx],
                              onset_to_wake_ns=t-marks[i], wake_to_next_in_ns=delay,
                              gap_ns=rx['gaps_ns'][i], inside=i in on))
    joined = {i+1 for i in slow & on}
    match = pairs(rx)
    other = pairs(rx, 510)
    by_family = {}
    if separate is not None:
        check(separate != receiver and separate > 0, 'comparison task')
        reference = overlaps([(a, b) for a, b, p in timeline if p == separate])
        group = [(a, b) for a, b, p in timeline if p in family]
        eligible = list(intersections(group, ready))
        family_times = dict(resident=overlaps(group), ready=overlaps(eligible),
                            ready_vector_tick=overlaps(intersections(eligible, irq)))
        for key, ids in [('all', range(len(reference))),
                         ('slow_excluding_task', [i for i in slow if not reference[i]])]:
            by_family[key] = dict(n=len(ids), seen=sum(family_times['resident'][i] > 0 for i in ids),
                                  **{k+'_ns': sum(v[i] for i in ids) for k, v in family_times.items()})
    return dict(family=by_family, wakes=wake_rows, tick_spacing=dict(Counter(b-a for a,b in zip(tick_ids, tick_ids[1:]))),
                switch_ins=sum(start <= a < end for a in first),
                new_direct=sum(is_direct for t,is_direct in created if start <= t < end),
                new_total=sum(start <= t < end for t,_ in created),
                all=summary(range(len(marks)-1)), slow_with=summary(slow & on),
                slow_without=summary(slow-on), short_with=summary(on-slow), pairs=len(match),
                pairs_both=sum(i in joined and j in joined for i,j in match),
                pairs_510=len(other), pairs_510_both=sum(i in joined and j in joined for i,j in other))
