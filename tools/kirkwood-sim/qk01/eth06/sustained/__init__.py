# SPDX-License-Identifier: GPL-3.0-or-later
"""ETH-06 F3. Offline reduction of serial consumer completions on one clock."""
from bisect import bisect_right

NS = 1_000_000_000
MIB = 1 << 20
EDGES = (2_000_000_000, 1 << 31, 1 << 32)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def minimum(times, totals, stop, width):
    """Minimum delivered bytes in (t,t+width]. Only a left-edge exit can lower it."""
    if stop < width:
        return None
    best, start, j = totals[-1], 0, 0
    for i, t in enumerate(times):
        if t > stop - width:
            break
        while j + 1 < len(times) and times[j+1] <= t + width:
            j += 1
        delta = totals[j] - totals[i]
        if delta < best:
            best, start = delta, t
    return dict(start_ns=start, bytes=best, MiB_s=best * NS / (width * MIB))


def recovery(times, totals, stop, end, reference_Bps):
    """Two complete seconds at >=90% of a declared undisturbed reference."""
    def value(t):
        return totals[bisect_right(times, t)-1]

    streak = 0
    for t in range(end + NS, stop + 1, NS):
        amount = value(t) - value(t-NS)
        streak = streak + 1 if amount*10 >= reference_Bps*9 else 0
        if streak == 2:
            return dict(confirmed_ns=t-end, censored=False)
    return dict(confirmed_ns=None, censored=True, follow_up_ns=stop-end)


def measure(rows, size, *, stop=None, phase=None, reference_Bps=None):
    """Rows are (read_start_ns, completion_ns, cumulative_useful_B).

    Origin immediately before consumption, completion is the first instant
    these bytes are visible here. A cut short stream needs an explicit stop.
    """
    require(type(size) is int and size > 0, 'size')
    require(type(rows) is list, "ordered reads")
    times, totals = [0], [0]
    gaps = []
    for a, b, count in rows:
        require(all(type(x) is int for x in (a, b, count)), 'integer row')
        require(times[-1] <= a < b and totals[-1] < count <= size, 'serial progress')
        gaps.append((b-times[-1], times[-1], totals[-1]))
        times.append(b)
        totals.append(count)
    complete = totals[-1] == size
    if stop is None and complete:
        stop = times[-1]
    require(type(stop) is int and stop >= times[-1] and stop > 0, 'stop')
    require(not complete or stop == times[-1], 'exclude post-EOF time')
    if not complete:
        gaps.append((stop-times[-1], times[-1], totals[-1]))
    gap, when, offset = max(gaps, key=lambda x: x[0])
    pauses = [g for g in gaps if g[0] >= NS//2]
    first = None
    if pauses:
        length, start, pos = pauses[0]
        first = dict(start_ns=start, offset_B=pos, length_ns=length,
                     censored=not complete and pos == totals[-1])
    left, right = 0, stop
    if phase is not None:
        left, right = phase
        require(type(left) is int and type(right) is int and
                0 <= left < right <= stop, 'phase')
    latencies = sorted(b-a for a, b, _ in rows if b > left and a < right)
    n = len(latencies)
    stats = dict(count=n, p99_ns=latencies[(99*n-1)//100] if n else None,
                 max_ns=latencies[-1] if n else None)
    regain = None
    if reference_Bps is not None:
        require(phase is not None and type(reference_Bps) is int and reference_Bps > 0,
                'phase and reference')
        regain = recovery(times, totals, stop, right, reference_Bps)
    # First delivery strictly beyond the edge. EOF exactly at the edge is insufficient.
    crossings = []
    for edge in EDGES:
        i = bisect_right(totals, edge)
        if i < len(totals):
            crossings.append(dict(edge_B=edge, before_B=totals[i-1], after_B=totals[i],
                                  completion_ns=times[i], gap_ns=times[i]-times[i-1]))
    return dict(complete=complete, duration_ns=stop, received_B=totals[-1],
                first_delivery_ns=times[1] if rows else None,
                first_gap_ge_500ms=first, count_ge_500ms=len(pauses),
                longest_gap_ns=gap, gap_start_ns=when, gap_offset_B=offset,
                tail_censored_ns=None if complete else stop-times[-1],
                minima={str(w): minimum(times, totals, stop, w*NS) for w in (1, 5)},
                latency=stats, phase_ns=phase, reference_Bps=reference_Bps,
                recovery=regain, crossings=crossings)
