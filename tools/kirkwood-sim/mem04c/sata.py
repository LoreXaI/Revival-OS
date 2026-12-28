# SPDX-License-Identifier: GPL-3.0-or-later
"""MEM-04C. Keep the PCIe EDMA device and the SIM-08 producer clocks intact.

All times are integer microseconds. The two artificial ports share HC0.
No timestamps below come from tracing hardware completions.
"""

import json
from collections import deque
from csv import DictReader
from heapq import heappop, heappush
from random import Random

from devices.edma import Controller
from sim08.governor import ceildiv, peak
from sim08.release import carry, drbd, pacing

from mem04c import HERE, PHY, check, read, sha

BASE = HERE.parents[2]
OLD = BASE / "docs/evidence/v1.91-rc1/sata-mv/sim/comparisons.tsv"
SOLO = PHY / "solo.json"
PROFILES = dict(
    A=(0, 0),
    B=(2, 50),
    C=(2, 100),
    D=(4, 100),
    E=(4, 250),
    P5=(2, 5),
    P16=(2, 16),
    P32=(2, 32),
)
GEOMETRIES = [(64, 4), (128, 2), (256, 1), (128, 4), (256, 2)]
INF = 10**18


def p99(series):
    return sorted(series)[ceildiv(99 * len(series), 100) - 1]


def historic():
    with OLD.open() as f:
        rows = list(DictReader(f, delimiter="\t"))
    fewer = [r for r in rows if int(r["delta_irq_actions"]) < 0]
    worse = [r for r in fewer if int(r["delta_arrival_p99_us"]) > 0]
    check((len(rows), len(fewer), len(worse)) == (192, 104, 104), "SATA-MV drift")
    return dict(
        sha256=sha(OLD),
        pairs=len(rows),
        fewer=len(fewer),
        p99_worse_if_fewer=len(worse),
    )


def reference():
    solo = read(SOLO)["solo"]
    reads = sum(x["read_ios"] for x in solo["members"])
    kib = sum(x["read_sectors"] for x in solo["members"]) // 2
    irq = solo["irq_groups"]["storage"]
    span = round(solo["span_s"] * 10**6)
    check(
        (reads, kib, irq, span) == (29006, 3528000, 28998, 47870000),
        "isolated window drift",
    )
    return dict(
        sha256=sha(SOLO),
        reads=reads,
        span_us=span,
        irq_group=irq,
        physical_KiB=kib,
        mean_KiB=round(kib / reads, 5),
        irq_per_physical_MiB=round(irq * 1024 / kib, 5),
        cpu_pp_half_10us=round(500 * irq / span, 5),
        us_per_point_half=round(span / (50 * irq), 5),
    )


def arrivals(pattern, n, span):
    """Fixed count and observation horizon. The random case conditions on both."""

    def step(i):
        return i * span // n

    if pattern == "iid":
        rng = Random(7042)
        return sorted((rng.randrange(span), i % 2) for i in range(n))
    if pattern == "even":
        return [(step(i), i % 2) for i in range(n)]
    if pattern == "pair":
        return [(step(i - i % 2) + 10 * (i % 2), i % 2) for i in range(n)]
    if pattern == "burst":
        return [(step(i - i % 8) + 8 * (i % 8), i % 2) for i in range(n)]
    raise ValueError(pattern)


def deliver(c):
    check(c.route.consume(c.now) and c.irq(), "unhandled PCIe action")


def drained(c, n):
    c.verify()
    check(
        c.quiet() and c.issued == len(c.wait) == sum(c.batch) == n, "undrained commands"
    )


def notification(trace, profile, mask=0):
    """Open loop. One synthetic command per post, solely for EDMA identity."""
    c = Controller("pcie", *PROFILES[profile])
    tags = [0, 0]
    i = 0
    check(0 <= mask < 4000, "IRQ mask duration")
    while i < len(trace) or c.deadline is not None or c.route.next_us() is not None:
        due = c.route.next_us()
        if due is not None and due % 4000 < mask:
            due += mask - due % 4000
        c.now = min(
            trace[i][0] if i < len(trace) else INF,
            c.deadline or INF,
            due if due is not None else INF,
        )
        c.expire()
        while i < len(trace) and trace[i][0] == c.now:
            p = trace[i][1]
            tag = tags[p] % 31
            tags[p] += 1
            c.post(p, tag, ident=c.issue(p, tag))
            i += 1
        if due == c.now:
            deliver(c)
    drained(c, len(trace))
    return [c.callbacks, p99(c.wait), max(c.batch), c.now - trace[-1][0]]


def demand():
    """Record offer times once. New completions cannot retrain these clocks."""
    series = {
        "native": pacing.simulate("native", cap=None)[0],
        "limit32": pacing.simulate("native", cap=32)[0],
        "carry32": pacing.simulate(carry.Carry(), cap=32)[0],
        "dynamic32": drbd.simulate(mode="dynamic", cap=32)["events"],
    }
    for rows in series.values():
        check(len(rows) >= 2048 and all(r[2] == 64 for r in rows), "logical dose")
    return {key: [r[0] for r in rows[:2048]] for key, rows in series.items()}


def chain(
    offers,
    kib,
    depth,
    profile,
    *,
    fixed=10,
    command=20,
    cpu_mib=24000,
    slower=False,
    interference=False,
):
    """Return admission credit after both members and the CPU comparison.

    IRQ service can interrupt a comparison, never a previous IRQ. A stressor
    holds the core for 100 us (non-preemptible) then 300 us (preemptible)
    at each 2 MiB of issued work. All demand is drained, including stress.
    """
    group = kib // 64
    check(
        (kib, depth) in GEOMETRIES and offers and len(offers) % group == 0,
        "logical geometry",
    )
    check(min(fixed, command, cpu_mib) >= 0, "costs")
    c = Controller("pcie", *PROFILES[profile])
    compare = ceildiv(cpu_mib * kib, 1024)
    delays = [
        ceildiv(kib * 10**6, rate * 1024) + 40 for rate in (96, 72 if slower else 96)
    ]
    n = len(offers) // group
    posts, ready, backlog, tail = [], [], deque(), [0, 0]
    issued = done = hard_end = extra_end = used = extra = 0
    done_at = []
    handled = []
    comp_end = None
    worst = 0
    while done < n:
        # The producer itself takes no modeled CPU. It can submit between
        # comparison slices, outside IRQ and injected unavailability.
        submit = (
            max(offers[(issued + 1) * group - 1], hard_end, extra_end, c.now)
            if issued < n and issued - done < depth
            else INF
        )
        due = c.route.next_us()
        irq = max(due, hard_end) if due is not None else INF
        now = min(
            submit,
            irq,
            c.deadline or INF,
            posts[0][0] if posts else INF,
            comp_end if comp_end is not None else INF,
        )
        check(c.now <= now < INF, "clock or credit deadlock")
        c.now = now
        c.expire()
        while posts and posts[0][0] == now:
            _, index, p, ident = heappop(posts)
            c.post(p, index % 31, ident=ident)
            ready.append(index)
        if comp_end == now:
            done_at.append([now])
            done += 1
            comp_end = None
        if irq == now:
            deliver(c)
            check(len(ready) == c.batch[-1], "snapshot mismatch")
            cost = fixed + command * len(ready)
            handled.extend(t + cost for t in c.wait[-len(ready) :])
            used += cost
            hard_end = now + cost
            if extra_end > now:
                extra_end += cost
            if comp_end is not None:
                comp_end += cost
            # A single comparison even when both were drained together.
            for index in sorted(set(ready)):
                if 2 * index + 1 in c.retired and 2 * index + 2 in c.retired:
                    backlog.append(index)
            ready.clear()
        if submit == now and now >= max(hard_end, extra_end):
            for p in (0, 1):
                ident = c.issue(p, issued % 31)
                tail[p] = max(now, tail[p]) + delays[p]
                if slower and p == 1 and issued * kib == 8192:
                    tail[p] += 12000
                heappush(posts, (tail[p] + 10 * p, issued, p, ident))
            issued += 1
            worst = max(worst, (issued - done) * kib)
            if interference and issued * kib % 2048 == 0:
                hard_end = now + 100
                extra_end = now + 400
                extra += 400
                if comp_end is not None:
                    comp_end += 400
        if backlog and comp_end is None:
            index = backlog.popleft()
            check(index == done, "members must complete in sequence")
            comp_end = max(now, hard_end, extra_end) + compare
            used += compare
    drained(c, 2 * n)
    check(not backlog and not posts and c.now >= used + extra, "CPU accounting")
    dose = n * kib
    check(len(handled) == 2 * n, "missing IRQ duration")
    gap = max(b[0] - a[0] for a, b in zip([[0]] + done_at, done_at))
    return [
        c.callbacks,
        p99(c.wait),
        max(c.batch),
        worst,
        c.now,
        round(used * 1024 / dose, 3),
        round(dose * 10**6 / (1024 * c.now), 3),
        peak(done_at, 10000, 0) * group,
        gap,
        p99(handled),
        extra,
    ]


def report():
    ref = reference()
    n, span = ref["reads"], ref["span_us"]
    direct = []
    for shape in ("even", "pair", "iid", "burst"):
        for profile in PROFILES:
            size = n if shape in ("even", "pair") and profile in ("A", "B") else 2048
            events = arrivals(shape, size, round(span * size / n))
            direct.append([shape, profile, size, 0, *notification(events, profile)])
    for profile in ("A", "B", "E"):
        trace = arrivals("pair", 2048, round(span * 2048 / n))
        direct.append(["pair", profile, 2048, 400, *notification(trace, profile, 400)])
    clocks = demand()
    grid = []
    for name, offers in clocks.items():
        for kib, depth in GEOMETRIES:
            for profile in ("A", "B", "E"):
                grid.append(
                    [
                        name,
                        kib,
                        depth,
                        profile,
                        "base",
                        *chain(offers, kib, depth, profile),
                    ]
                )
    for tag, kw in [
        ("zero", dict(fixed=0)),
        ("high", dict(fixed=40)),
        ("slow", dict(slower=True)),
        ("busy", dict(interference=True)),
        ("free", dict(fixed=0, command=0, cpu_mib=0)),
    ]:
        for kib, depth in [(128, 2), (256, 1)]:
            for profile in ("A", "B", "E"):
                grid.append(
                    [
                        "native",
                        kib,
                        depth,
                        profile,
                        tag,
                        *chain(clocks["native"], kib, depth, profile, **kw),
                    ]
                )
    return dict(
        schema="mem04c-hc0-v1",
        historic=historic(),
        reference=ref,
        profiles={k: list(v) for k, v in PROFILES.items()},
        synthetic=True,
        open_columns=[
            "pattern",
            "profile",
            "responses",
            "mask_us",
            "actions",
            "p99_post_drain_us",
            "max_batch",
            "tail_us",
        ],
        open_rows=direct,
        closed_logical_MiB=128,
        closed_columns=[
            "offer",
            "KiB",
            "depth",
            "profile",
            "test",
            "actions",
            "p99_post_drain_us",
            "max_batch",
            "peak_admitted_KiB",
            "end_us",
            "cpu_storage_us_MiB",
            "logical_MiB_s",
            "done10_KiB",
            "max_gap_us",
            "p99_post_irq_end_us",
            "external_cpu_us",
        ],
        closed_rows=grid,
    )


if __name__ == "__main__":
    print(json.dumps(report(), sort_keys=True))
