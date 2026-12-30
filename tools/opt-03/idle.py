# SPDX-License-Identifier: GPL-2.0
"""UP, H3 ABI 2, S7 only. All intervals are ns, including ticks and hard IRQ.

A cycle ends when both the supervisor and its new sleep child block. Keep
the later work of the other children separate and require observed deaths
before reporting an extended total. Neither exec nor return codes are in S7.
"""
from collections import defaultdict
import family
from supervision import fixture

check = family.check
DEAD = 128                  # Linux 6.12, TASK_DEAD in prev_state
WAIT = 8193                 # TASK_INTERRUPTIBLE | TASK_FREEZABLE on H3
DELAY = 15_000_000_000      # Native loop and BusyBox run both request sleep 15


def schedule(rows):
    prev = None
    switches = []
    opened = None
    dead = set()
    for t, pid, g, e, a in rows:
        check(g == 7 and (prev is None or prev == pid), 'inconsistent owner')
        check(pid not in dead, 'task after exit')
        prev = pid
        if e == 8:
            check(opened is None, 'nested vector')
            opened = a[0]
        if e == 9:
            check(opened == a[0], 'vector mismatch')
            opened = None
        if e == 1:
            check(pid == a[0] and opened is None, 'switch origin or open vector')
            if a[2] == DEAD:
                check(not a[3] and pid > 0, 'invalid exit')
                dead.add(pid)
            prev = a[1]
            check(prev not in dead, 'resumed dead task')
            switches.append((t, prev))
    check(opened is None, 'truncated vector')
    check(len(switches) > 2, 'missing switches')
    return [(lo, hi, p) for (lo, p), (hi, _) in zip(switches, switches[1:])]


def _begin(first, wakes, durations, deaths, children, numbers, births, stops):
    """Align the first run after the previous waiter exits, not just the fork."""
    candidates = [(t, pid) for t, pid in wakes if t < births[first][1]]
    if not candidates:
        return None
    wake, source = candidates[-1]
    runs = [a for a, _ in durations[0] if wake < a < births[first][1]]
    if not runs or not wake < deaths.get(source, 0) <= runs[0]:
        return None
    if source in numbers:
        previous = numbers[source]
        # Distinguish the end of a slow-path check from a prior sleep.
        if (births[previous][0] != 0 or children.get(previous)
                or wake - births[previous][1] < DELAY
                or not any(a < wake and state == WAIT and not preempt
                           for a, state, preempt in stops[previous])):
            return None
    # A previous activation cannot authorize a fresh fork after blocking.
    if any(wake <= t < births[first][1] and state and not preempt
           for t, state, preempt in stops[0]):
        return None
    return runs[0]


def _wait(stops, birth):
    """Skip involuntary and runnable switches. Never close on preemption."""
    for t, state, preempt in stops:
        if t > birth and not preempt and state:
            return t if state == WAIT else None
    return None


def _tail(members, expected, hi, durations, stops, irq):
    """Count only children whose terminal switch has actually been observed."""
    missing = []
    rows = []
    pieces = []
    for i, tid in enumerate(members[1:-1], 1):
        if not stops[tid] or stops[tid][-1][1:] != (DEAD, 0):
            missing.append(i)
            continue
        late = [(a, b) for a, b in durations[tid] if a >= hi]
        if late:
            pieces.extend(late)
            rows.append(dict(id=i, branch=expected[i]['branch'], end_ns=late[-1][1],
                             **residual(late, irq)))
    totals = residual(sorted(pieces), irq)
    if missing:
        totals = dict.fromkeys(totals)
    return dict(complete=not missing, missing=missing, members=rows, **totals)


def quiet(blob, root, profile):
    """Identify the requested ordered shape. A shape alone cannot prove health.

    In particular a native check with a busy lock can also have just one
    sleep child. A separate witness is required for actual fast-path success.
    """
    h, rows = family.trace.unpack(blob)
    check(root > 0 and h['mask'] == 64 and h['mode'] == 0, 'not passive S7')
    spans = schedule(rows)
    numbers, births, children, vectors = family.tree(rows, root)
    irq = family.periodic.union(vectors)
    durations = defaultdict(list)
    for start, end, p in spans:
        if p in numbers:
            durations[numbers[p]].append((start, end))
    wakes = [(t, p) for t, p, _, e, a in rows if e == 2 and a[0] == root]
    stops = defaultdict(list)
    deaths = {}
    for t, p, _, e, a in rows:
        if e == 1:
            if a[2] == DEAD:
                deaths[p] = t
            if p in numbers:
                stops[numbers[p]].append((t, a[2], a[3]))
    native = profile == 'native'
    if native:
        expected = [dict(creator=None, proposed='supervise', branch='control'),
                    dict(creator=0, proposed='sleep 15', branch='control')]
        target = {0: [1]}
    else:
        expected = fixture.expected(profile)
        target = fixture.shape(profile)
    ids = children.get(0, [])
    groups = []
    for pos, k in enumerate(ids):
        if not native and pos + 1 >= len(ids):
            continue
        last = k if native else ids[pos+1]
        if last-k != len(expected)-2 or children.get(last):
            continue
        members = [0] + list(range(k, last+1))
        mapping = {old: new for new, old in enumerate(members)}
        if any(c not in mapping for p in members[1:] for c in children.get(p, [])):
            continue
        shape = {mapping[pid]: [mapping[j] for j in v if j in mapping]
                 for pid, v in children.items() if pid in mapping}
        if shape != target:
            continue
        lo = _begin(k, wakes, durations, deaths, children, numbers, births, stops)
        if lo is None or not all(durations[tid] for tid in members[1:]):
            continue
        if not native:
            # check must exit, waking its parent before launch of sleep.
            if not any(k == numbers.get(p) and births[k][1] < t < deaths.get(p, 0)
                       <= births[last][1] for t, p in wakes):
                continue
        birth = births[last][1]
        parent_end = _wait(stops[0], birth)
        sleep_end = _wait(stops[last], birth)
        if not parent_end or not sleep_end:
            continue
        # A visible short-lived child cannot be the ordinary 15-second
        # delay. Do not normalize the child of a failed check into sleep.
        if any(numbers.get(pid) == last and when - birth < DELAY for when, pid in wakes):
            continue
        hi = max(parent_end, sleep_end)
        if hi >= spans[-1][1] or any(lo <= births[j][1] <= hi and j not in mapping for j in ids):
            continue
        pieces = defaultdict(list)
        counts = defaultdict(int)
        table = []
        for i, tid in enumerate(members):
            entry = expected[i]
            included = [(max(a, lo), min(b, hi)) for a, b in durations[tid] if a < hi and b > lo]
            if not included:
                break
            branch = entry['branch']
            counts[branch] += int(i != 0)
            pieces[branch].extend(included)
            table.append(dict(id=i, creator=entry['creator'], hypothesis=entry['proposed'],
                              branch=branch, **residual(included, irq)))
        if len(table) != len(expected):
            continue
        total = residual(sorted(row for v in pieces.values() for row in v), irq)
        check(total['current_ns'] <= hi-lo and all(total[key] == sum(v[key] for v in table)
              for key in total), 'time accounting')
        tail = _tail(members, expected, hi, durations, stops, irq)
        extended = total['residual_ns'] + tail['residual_ns'] if tail['complete'] else None
        groups.append(dict(start_ns=lo, end_ns=hi, elapsed_ns=hi-lo,
                           branches={k: dict(children=counts[k], **residual(sorted(arcs), irq))
                                     for k, arcs in pieces.items()}, members=table,
                           tail=tail, with_tail_residual_ns=extended, **total))
    return groups


def residual(intervals, irq):
    elapsed = sum(b-a for a, b in intervals)
    masked = sum(b-a for a, b in family.periodic.intersections(intervals, irq))
    check(elapsed >= masked, 'overlap')
    return dict(current_ns=elapsed, vector_ns=masked, residual_ns=elapsed-masked)


def wakes(blob, tid):
    h, rows = family.trace.unpack(blob)
    check(h['mask'] == 64 and h['mode'] == 0 and tid > 0, 'not passive S7')
    times = [ns for ns, p, g, e, a in rows if e == 2 and a[0] == tid]
    gaps = [b-a for a, b in zip(times, times[1:])]
    return dict(wakes=len(times), intervals_ns=gaps,
                near_310=sum(308000000 <= d <= 312000000 for d in gaps))
