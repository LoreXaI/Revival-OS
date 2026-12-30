# SPDX-License-Identifier: GPL-2.0
"""Align a validated, single-thread RX84 COPY/FULL with its UP S7 timeline.

The inferred thread is the unique task current at every userspace clock read.
This is a consistency check, not an executable identity or socket trace.
No extrapolation over an open edge. No joining clocks across machines.
"""
from bisect import bisect_left, bisect_right
from itertools import accumulate
import events


def check(ok, label):
    if not ok:
        raise ValueError(label)


def _identity(rows, stamps):
    switches = []
    current = vector = None
    for i, (ns, pid, g, e, a) in enumerate(rows):
        if i:
            check(rows[i-1][0] <= ns, 'time order')
        check(current is None or pid == current, 'discontinuous current')
        if (g, e) == (7, 8):
            check(vector is None, 'duplicate vector')
            vector = ns
        elif (g, e) == (7, 9):
            check(vector is not None, 'open vector')
            k = bisect_right(stamps, vector)
            check(k == len(stamps) or stamps[k] >= ns, 'userspace stamp inside softirq')
            vector = None
        if (g, e) == (7, 1):
            check(vector is None, 'switch inside action')
            state = events.decode(g, e, a)
            check(pid == state['prev'], 'switch owner')
            current = state['next']
            switches.append((ns, current))
    check(vector is None, 'unfinished vector')
    times = [s for s, _ in switches]
    owners = set()
    for stamp in stamps:
        j = bisect_left(times, stamp)
        check(0 < j < len(times) and times[j] != stamp, 'unbounded or tied clock')
        owners.add(switches[j-1][1])
    check(len(owners) == 1 and 0 not in owners, 'inconsistent owner')
    tid = owners.pop()
    new = [t for t, _, g, e, a in rows if (g, e) == (7, 3) and a[0] == tid]
    check(len(new) == 1 and new[0] < stamps[0], 'missing creation or reused task')
    spans = [(a, b, pid) for (a, pid), (b, _) in zip(switches, switches[1:])]
    check(new[0] <= min(a for a, b, pid in spans if pid == tid), 'earlier incarnation')
    return tid, spans


def _overlap(edges, spans):
    """Sum wall time in disjoint spans within each half-open transfer gap."""
    result = [0] * (len(edges)-1)
    previous = 0
    for a, b in spans:
        check(previous <= a <= b, 'overlapping spans')
        previous = b
        i = max(0, bisect_right(edges, a)-1)
        while i < len(result) and edges[i] < b:
            result[i] += max(0, min(b, edges[i+1])-max(a, edges[i]))
            i += 1
    return result


def report(header, rows, record):
    """Use only the original row order from trace.unpack and bound RX84 record."""
    check(header['mask'] & 64 and not header['lost'] and header['reason'] == 1 and
          len(rows) == header['count'], 'S7 unavailable')
    base = record['start_mono_ns']
    first = base + record['first_ns']
    gaps = record['gaps_ns']
    end = base + record['elapsed_ns']
    marks = list(accumulate(gaps, initial=end-sum(gaps)))
    check(len(marks) == 16*record['mib'] and all(g > 0 for g in gaps) and
          header['start'] <= base < first <= marks[0] < end <= header['end'], 'clock coverage')
    tid, spans = _identity(rows, [base, first, *marks])
    # Endpoints here are RX84 clock reads, never injected into the kernel log.
    segment = [(base, tid, 0, 0, ())]
    segment.extend(row for row in rows if base < row[0] < end)
    segment.append((end, tid, 0, 0, ()))
    sched = events.scheduler(segment, tid)
    away = sched['away_wake_resume_ns']
    blocked = _overlap(marks, ((a, b) for a, b, c in away))
    ready = _overlap(marks, ((b, c) for a, b, c in away))
    running = _overlap(marks, ((a, b) for a, b, p in spans if p == tid))
    actions = events.net_rx_actions(rows)['actions']
    net = _overlap(marks, ((s['start_ns'], s['end_ns']) for s in actions))
    in_task = _overlap(marks, ((s['start_ns'], s['end_ns']) for s in actions if s['pid'] == tid))
    for i, duration in enumerate(gaps):
        check(blocked[i] + ready[i] + running[i] == duration and in_task[i] <= running[i]
              and in_task[i] <= net[i] <= duration, 'inconsistent timeline')
    result = dict(inferred_tid=tid, clock_reads=len(marks)+2)
    for name, selected in [('all', range(len(gaps))), ('over2ms', [i for i, g in enumerate(gaps) if g > 2000000])]:
        group = dict(n=len(selected))
        for key, times in (('elapsed', gaps), ('blocked', blocked), ('runnable', ready),
                           ('current', running), ('net_rx', net), ('net_rx_current', in_task)):
            group[key+'_ns'] = sum(times[i] for i in selected)
        group['gaps_waiting_runnable'] = sum(ready[i] > 0 for i in selected)
        group['gaps_blocked'] = sum(blocked[i] > 0 for i in selected)
        result[name] = group
    return result
