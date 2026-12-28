# SPDX-License-Identifier: GPL-3.0-or-later
"""Pre-GRO burst envelopes on the receiver clock, separate from wire occupancy."""

from bisect import bisect_left
from collections import Counter
from itertools import pairwise
from statistics import median

from phy01 import clock
from sim07c import ackclock, gro

from . import canonical, check, source


def envelope(ts, spans, acks):
    """Minimum variation of wire-to-hook delay at 1 Gbit/s, assuming one frame/event."""
    check(
        len(ts) == len(spans) > 0 and all(t < u for t, u in pairwise(ts)), "timestamps"
    )
    check(
        spans[0][0] == 0 and all(a[1] == b[0] for a, b in pairwise(spans)),
        "noncontiguous",
    )
    # Max of sum(frame time after i through j) - elapsed(i,j) over all i<=j.
    best = debt = left = begin = end = 0
    peak = at = 0
    dates = [a[0] for a in acks]
    check(dates == sorted(dates) and dates[0] < ts[0], "ACK coverage")
    for j, (lo, hi) in enumerate(spans):
        if j:
            debt += (hi - lo + 90) * 8 - (ts[j] - ts[j - 1])
            if debt < 0:
                debt = 0
                left = j
            if debt > best:
                best, begin, end = debt, left, j
        advanced = max(0, acks[bisect_left(dates, ts[j]) - 1][1])
        check(advanced <= lo, "ACK ahead")
        if hi - advanced > peak:
            peak, at = hi - advanced, j
    full = all(hi - lo == gro.MSS for lo, hi in spans[begin : end + 1])
    elapsed = ts[end] - ts[begin]
    return {
        "delay_range_min_ns": best,
        "first": begin + 1,
        "last": end + 1,
        "span_ns": elapsed,
        "min_received_at_first": end - begin + 1 - elapsed // gro.FRAME
        if full
        else None,
        "unacked_at_hook_max_B": peak,
        "peak_at": at + 1,
        "peak_ns": ts[at],
        "first_ack": next((a[:2] for a in acks if a[0] >= 0 and a[1] > 0), None),
    }


def observe(rows, delivery, cfg):
    series = []
    tails = []
    transitions = Counter()
    bounds = []
    for i, (r, ref) in enumerate(zip(rows, delivery, strict=True), 1):
        ts, spans = gro.decode_row(r, ref)
        a = r["acks"]
        series.append((ts, spans, a))
        groups = clock.groups(ts, spans, a, cfg["cluster_ns"])
        transitions.update(f"{m[0]}-{n[0]}" for m, n in pairwise(groups))
        dates = [x[0] for x in a]
        for (u, v), (n, _, exact, _) in zip(
            gro.cluster(r["dt"], cfg["cluster_ns"])[1:-1], groups, strict=True
        ):
            if exact and n == 16:
                tails.append(dates[bisect_left(dates, ts[u])] - ts[v - 1])
        if all(x[1] == y[0] for x, y in pairwise(spans)):
            bounds.append(dict(read=i, **envelope(ts, spans, a)))
    result = canonical(clock.project(series, cfg))
    return {
        "fixed": result["fixed"],
        "transitions": transitions,
        "ack_after_last_median_ns": median(tails),
        "continuous": bounds,
        "peak_B_median": median(x["unacked_at_hook_max_B"] for x in bounds),
        "over32": [
            x["read"] for x in bounds if x["unacked_at_hook_max_B"] > 32 * gro.MSS
        ],
    }


def compare(a):
    old = source("old")
    raw, win = source("gro"), source("windows")
    check(raw["capture"] == win["capture"] == old["capture_sha256"], "94")
    prior = source("prior")["clock"]
    before = observe(
        [
            dict(r, acks=w["acks"])
            for r, w in zip(raw["reads"], win["reads"], strict=True)
        ],
        old["observer"]["delivery"],
        prior,
    )
    after = observe(
        a["client"]["on"]["reads"], source("igb")["receiver"]["delivery"], prior
    )
    check(after["fixed"] == source("clock")["fixed"], "frozen score")
    return {"94": before, "96": after}


def simulate(*, credit=32, ring=64, hold_ns=0, ack_ns=0, period_ns=192000, count=724):
    """G13 subset, no loss recovery. One initial poll deferral and local ACK scheduling.
    In-order DMA and constant service allow scheduling arrivals without a heap.
    """
    check(
        all(type(x) is int for x in (count, credit, ring, hold_ns, ack_ns, period_ns))
        and min(count, credit, ring) > 0
        and min(hold_ns, ack_ns, period_ns) >= 0,
        "scenario",
    )
    arrivals = []
    service = []
    acks = [[-1, 0]]
    groups = []
    line = back = free_at = peak = 0
    poll = hold_ns

    def send(until, t):
        nonlocal line
        while len(arrivals) < min(count, until):
            line = max(line, t) + gro.FRAME
            arrivals.append(line)

    send(credit, 0)
    # Ring consumed on arrival, replenished in chunks of 16 or on poll exit.
    while len(service) < count:
        start = i = len(service)
        t = max(poll, arrivals[i] + 1000)
        poll = t + period_ns
        while i < len(arrivals) and arrivals[i] + 1000 <= t:
            t += 800
            used = bisect_left(arrivals, t + 1) - free_at
            peak = max(used, peak)
            if used > ring:
                return {"first_drop": free_at + ring + 1, "peak_used": ring}
            service.append(t)
            i += 1
            if i - free_at == 16:
                free_at = i
        free_at = i
        groups.append(i - start)
        emit = t + ack_ns
        acks.append([emit, i * gro.MSS])
        back = max(back, emit) + 720
        send(i + credit, back + 10000)
    spans = [(i * gro.MSS, (i + 1) * gro.MSS) for i in range(count)]
    bounds = envelope(service, spans, acks)
    return {
        "first_drop": None,
        "peak_used": peak,
        "groups": dict(Counter(groups)),
        "acks": len(groups),
        "completion_ns": service[-1],
        "unacked_max_B": bounds["unacked_at_hook_max_B"],
        "delay_min_ns": bounds["delay_range_min_ns"],
        "first_group": groups[0],
    }


def sensitivity():
    reference = ackclock.simulate()
    base = simulate()
    check(
        all(
            reference[k] == base[k]
            for k in ("groups", "peak_used", "acks", "first_drop", "completion_ns")
        ),
        "G13",
    )
    return [
        {
            "credit": c,
            "ring": r,
            "hold_ns": h,
            "ack_ns": d,
            "result": simulate(credit=c, ring=r, hold_ns=h, ack_ns=d),
        }
        for c in (32, 64, 96)
        for r in (64, 128)
        for h in (0, 768000, 960000)
        for d in (0, 20000)
    ]
