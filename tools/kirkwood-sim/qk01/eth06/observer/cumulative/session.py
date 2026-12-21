# SPDX-License-Identifier: GPL-2.0-or-later
"""SYS-01. Reduce one verified session of sequential 49 MiB GETs.

The caller verifies payloads, worker identity, USER_HZ=100, service, transport
and guards. All time intervals use a single monotonic client clock. A boundary
brackets one cumulative counter read. It must fall wholly outside the GETs.
A shared boundary partitions CPU without overlap, but its neighboring deltas
may include work in gaps. CPU restricted to the active GETs is not observed.
"""
from math import isfinite

GET_MIB = 49
TICK_MS = 10
NS = 1_000_000_000


def _uint(row, key):
    n = row.get(key)
    if type(n) is not int or n < 0:
        raise ValueError("invalid " + key)
    return n


def _interval(row, label):
    if not isinstance(row, dict):
        raise ValueError("missing " + label)
    begin, end = _uint(row, "start_ns"), _uint(row, "end_ns")
    if begin >= end:
        raise ValueError("empty or reversed " + label)
    return begin, end


def _rate(numerator, denominator):
    try:
        result = numerator / denominator
    except OverflowError as exc:
        raise ValueError("unrepresentable rate") from exc
    if not isfinite(result) or (numerator and not result):
        raise ValueError("unrepresentable rate")
    return result


def measure(dose, boundaries, spans):
    """Return a JSON-safe, descriptive reduction. Invalid inputs raise ValueError.

    GET i (one-based) lies strictly between samples i-1 and i. Only interior
    samples can be None. The first and steady sections use [0,1] and [1,dose].
    A section with missing endpoints is null. A section with both endpoints
    needs no intermediate reads. Timing remains available for every valid GET.
    Integer fields preserve the original numerators for later comparisons.
    """
    if type(dose) is not int or dose < 1:
        raise ValueError("invalid dose")
    if not isinstance(spans, list) or len(spans) != dose:
        raise ValueError("expected one span per GET")
    if not isinstance(boundaries, list) or len(boundaries) != dose + 1:
        raise ValueError("expected dose + 1 boundaries")

    times = [_interval(s, "GET") for s in spans]
    gaps = [b[0] - a[1] for a, b in zip(times, times[1:])]
    if any(n <= 0 for n in gaps):
        raise ValueError("GETs must be strictly ordered and disjoint")
    durations = [e - s for s, e in times]

    missing = []
    worker = None
    previous = None
    for i, b in enumerate(boundaries):
        if b is None and 0 < i < dose:
            missing.append(i)
            continue
        lo, hi = _interval(b, "boundary")
        if (i and times[i - 1][1] >= lo) or (i < dose and hi >= times[i][0]):
            raise ValueError("boundary does not strictly separate GETs")
        token = b.get("worker")
        if type(token) is not str or not token or any(c.isspace() for c in token):
            raise ValueError("invalid worker token")
        if worker is not None and token != worker:
            raise ValueError("worker changed")
        worker = token
        ticks = (_uint(b, "user_ticks"), _uint(b, "system_ticks"))
        if previous is not None and any(y < x for x, y in zip(previous, ticks)):
            raise ValueError("counter decreased")
        previous = ticks

    def section(i, j):
        a, b = boundaries[i], boundaries[j]
        if i == j or a is None or b is None:
            return None
        count = j - i
        size = GET_MIB * count
        begin, end = times[i][0], times[j - 1][1]
        elapsed = end - begin
        active = sum(durations[i:j])
        user = b["user_ticks"] - a["user_ticks"]
        system = b["system_ticks"] - a["system_ticks"]
        ticks = user + system
        cpu = ticks * TICK_MS
        # Both intervals are inclusive min/max bounds, not point timestamps.
        pre = [begin - a["end_ns"], begin - a["start_ns"]]
        post = [b["start_ns"] - end, b["end_ns"] - end]
        return dict(
            first_get=i + 1, last_get=j, count=count, payload_mib=size,
            user_ticks=user, system_ticks=system, worker_ticks=ticks,
            worker_ms=cpu, worker_ms_per_get=_rate(cpu, count),
            worker_ms_per_mib=_rate(cpu, size),
            elapsed_ns=elapsed, active_ns=active, gap_ns=elapsed - active,
            elapsed_ns_per_get=_rate(elapsed, count),
            active_ns_per_get=_rate(active, count),
            throughput_mib_s=_rate(size * NS, elapsed),
            active_throughput_mib_s=_rate(size * NS, active),
            pre_ns=pre, post_ns=post,
            counter_span_ns=[b["start_ns"] - a["end_ns"],
                             b["end_ns"] - a["start_ns"]],
            # Two counters, each truncated independently at both endpoints.
            truncation_only_abs_lt_ms_per_get=_rate(2 * TICK_MS, count),
        )

    per_get = [section(i, i + 1) for i in range(dose)]
    return dict(
        schema="sys01-worker-session-v1", dose=dose, tick_ms=TICK_MS,
        cumulative=section(0, dose), first=per_get[0], steady=section(1, dose),
        per_get=per_get, missing_boundaries=missing,
        get_elapsed_ns=durations, inter_get_ns=gaps,
        cpu_scope="worker_between_samples_including_intervening_work",
        worker_active_only_ms=None, fit_allowed=False,
    )
