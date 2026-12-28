# SPDX-License-Identifier: GPL-3.0-or-later
"""SIM-08. Healthy ARM32 RAID1 check and independently offered mirrored writes."""

from collections import deque
from heapq import heappop, heappush
from itertools import pairwise

from ..governor import BLOCK, MIB, SECOND, WINDOW, ceildiv, rate

REGION = 1 << 17  # sectors
RESYNC_DEPTH = 32
WRITE = 4  # KiB
DOSE = 32 * MIB
PERIOD = 15625
ALIAS = 987  # First nonzero region colliding with region 0.


def bucket(sector):
    """raid1.h sector_to_idx. ARM32 hash_long, 4 KiB page of atomic_t."""
    return (((sector >> 17) * 0x61C88647) & 0xFFFFFFFF) >> 22


class SlotGate:
    """Periodic release of a fixed batch. Unspent grants expire at the next epoch."""

    def __init__(self, windows, limit):
        self.batch = windows * WINDOW // BLOCK
        self.span = windows * WINDOW * SECOND
        self.rate = rate(limit)
        self.position = 0

    def reserve(self, now):
        epoch = now * self.rate // self.span
        pos = max(self.position, epoch * self.batch)
        self.position = pos + 1
        return max(now, ceildiv((pos // self.batch) * self.span, self.rate))


def simulate(
    *,
    mode="pre",
    members=(96, 96),
    limit=32,
    windows=1,
    phase=0,
    region=0,
    depth=4,
    writes=64,
    period=PERIOD,
    compare_us=20,
):
    """Return full barrier, grant, write and completion timeline in integer µs.

    depth is an external admission bound. depth=32 leaves the native barrier
    test to stall a 32nd request after incrementing the counter.
    """
    if mode not in ("free", "pre", "post", "last"):
        raise ValueError("unknown placement")
    if (
        any(type(x) is not int or x <= 0 for x in (windows, depth, period))
        or depth > RESYNC_DEPTH
    ):
        raise ValueError("invalid batch, depth or arrival period")
    if (
        any(type(x) is not int or x < 0 for x in (phase, region, writes, compare_us))
        or region >= 1024
        or writes > 4096
    ):
        raise ValueError("invalid phase, region, work or time")
    if len(members) < 2 or None in members or limit is None:
        raise ValueError("require a RAID1 and positive rates")
    count = len(members)
    # Check confined to region zero. 4 KiB writes start at +48 MiB,
    # always disjoint from the range being checked.
    same = bucket(0) == bucket(region * REGION + 48 * 2048)
    service = [ceildiv(BLOCK * SECOND, rate(r)) for r in members]
    write_service = [ceildiv(WRITE * SECOND, rate(r)) for r in members]
    tails = [0] * count
    charged = [0] * count
    cpu_end = 0
    pre = SlotGate(windows, limit)
    gates = [SlotGate(windows, limit) for _ in members]
    # At equal times retire, accept foreground arrivals, then dispatch.
    LOWER, WRITTEN, ARRIVAL, RELEASE, RETRY = range(5)
    queue = []
    for i in range(writes):
        heappush(queue, (phase + i * period, ARRIVAL, i, 0))
    heappush(queue, (0, RETRY, 0, 0))
    records = []
    foreground = []
    waiting = deque()
    pending = raised = active = max_active = max_raised = 0
    held = grant = None
    busy = busy_start = 0
    requests = DOSE // BLOCK
    unreleased = [count] * requests
    ready = [0] * requests

    def submit(m, cost):
        tails[m] = max(now, tails[m]) + cost
        charged[m] += cost
        return tails[m]

    while queue:
        now = queue[0][0]
        while queue and queue[0][0] == now:
            _, kind, i, m = heappop(queue)
            if kind == LOWER:
                records[i][3] = now
                raised -= 1
                active -= 1
                if not raised:
                    busy += now - busy_start
            elif kind == WRITTEN:
                pending -= 1
            elif kind == ARRIVAL:
                waiting.append(now)
            elif kind == RELEASE:
                ready[i] = max(ready[i], submit(m, service[m]))
                unreleased[i] -= 1
                if not unreleased[i]:
                    cpu_end = max(cpu_end, ready[i]) + compare_us
                    heappush(queue, (cpu_end, LOWER, i, 0))
        if not same or not raised:
            while waiting:
                arrival = waiting.popleft()
                pending += 1
                end = max(submit(m, cost) for m, cost in enumerate(write_service))
                foreground.append([arrival, now, end])
                heappush(queue, (end, WRITTEN, 0, 0))

        while len(records) < requests and active < depth:
            if held is None:
                # The MD thread can reserve credit before entering raise_barrier.
                if mode == "pre":
                    if grant is None:
                        grant = pre.reserve(now)
                        if grant > now:
                            heappush(queue, (grant, RETRY, 0, 0))
                    if now < grant:
                        break
                if waiting:
                    break
                # nr_waiting checked only on entry. Once raised, wait behind
                # earlier foreground requests and the per-bucket depth test.
                held = now
                if not raised:
                    busy_start = now
                raised += 1
                max_raised = max(raised, max_raised)
            if (same and pending) or raised >= RESYNC_DEPTH:
                break
            i = len(records)
            last = now
            for m, gate in enumerate(gates):
                delayed = mode == "post" or (mode == "last" and m == count - 1)
                release = gate.reserve(now) if delayed else now
                last = max(last, release)
                heappush(queue, (release, RELEASE, i, m))
            records.append([held, now, last, None])
            active += 1
            max_active = max(active, max_active)
            held = grant = None

    expected = [
        s * requests + w * writes for s, w in zip(service, write_service, strict=True)
    ]
    if (
        pending
        or waiting
        or raised
        or active
        or held is not None
        or any(unreleased)
        or charged != expected
        or len(foreground) != writes
        or len(records) != requests
    ):
        raise RuntimeError("unbalanced issue, service, barriers or drain")
    latencies = sorted(end - arrival for arrival, _, end in foreground)
    waits = [start - arrival for arrival, start, _ in foreground]
    spans = [end - start for start, _, _, end in records]
    return {
        "records": records,
        "writes": foreground,
        "summary": {
            "check_us": cpu_end,
            "finish_us": now,
            "speed_MiB_s": round(DOSE * SECOND / (cpu_end * MIB), 6),
            "check_KiB": DOSE,
            "write_KiB": WRITE * writes,
            "member_service_us": charged,
            "compare_us": compare_us * requests,
            "peak_active": max_active,
            "peak_raised": max_raised,
            "busy_us": busy,
            "mean_barrier_us": round(sum(spans) / requests, 3),
            "max_barrier_us": max(spans),
            "mean_delay_inside_us": round(
                sum(last - start for _, start, last, _ in records) / requests, 3
            ),
            "max_issue_gap_us": max(b[1] - a[1] for a, b in pairwise(records)),
            "max_write_wait_us": max(waits, default=0),
            "writes_waited": sum(w > 0 for w in waits),
            "p95_write_us": latencies[ceildiv(95 * writes, 100) - 1]
            if writes
            else None,
            "max_write_us": max(latencies, default=None),
        },
    }


def report():
    """Deterministic matrix. Each row represents a whole fixed-dose replay."""
    scenarios = {
        "base": {},
        "alias": {"region": ALIAS},
        "other": {"region": 1},
        "triple": {"members": [96, 96, 96]},
        "slow": {"members": [96, 24]},
        "slower_last": {"members": [96, 48]},
        "slower_first": {"members": [48, 96]},
        "one": {"depth": 1},
        "kernel": {"depth": RESYNC_DEPTH},
        "two_windows": {"windows": 2},
        "four_windows": {"windows": 4},
        "eight_windows": {"windows": 8},
        "twenty_windows": {"windows": 20},
        "irregular_phase": {"period": 15501},
        "stress": {"writes": 1024, "period": 40},
    }
    columns = [
        "check_us",
        "finish_us",
        "speed_MiB_s",
        "busy_us",
        "mean_barrier_us",
        "max_barrier_us",
        "mean_delay_inside_us",
        "max_issue_gap_us",
        "writes_waited",
        "max_write_wait_us",
        "p95_write_us",
        "max_write_us",
    ]
    modes = ["free", "pre", "post", "last"]
    rows = []
    hits = 0
    for case, options in scenarios.items():
        phases = (
            (0, 1000, 2000, 3000)
            if case in ("base", "irregular_phase", "four_windows", "twenty_windows")
            else (1000,)
        )
        for phase in phases:
            summaries = {
                mode: simulate(mode=mode, phase=phase, **options)["summary"]
                for mode in modes
            }
            for cost in ("check_KiB", "write_KiB", "compare_us", "member_service_us"):
                if any(s[cost] != summaries["free"][cost] for s in summaries.values()):
                    raise ValueError("unmatched work")
            rows.append(
                [case, phase, *[[s[k] for k in columns] for s in summaries.values()]]
            )
            if case == "base":
                a, b = summaries["pre"], summaries["post"]
                hits += int(
                    abs(b["check_us"] / a["check_us"] - 1) <= 0.05
                    and a["mean_barrier_us"] <= 0.75 * b["mean_barrier_us"]
                    and a["max_write_us"] <= 0.75 * b["max_write_us"]
                )
    return {
        "schema": "sim08-raid1-barrier-v1",
        "fit_allowed": False,
        "defaults": {
            "members": [96, 96],
            "limit": 32,
            "windows": 1,
            "region": 0,
            "depth": 4,
            "writes": 64,
            "period": PERIOD,
            "compare_us": 20,
        },
        "check_KiB": DOSE,
        "block_KiB": BLOCK,
        "write_KiB": WRITE,
        "window_KiB": WINDOW,
        "scenarios": scenarios,
        "columns": columns,
        "row": ["case", "phase_us", *modes],
        "rows": rows,
        "successes": hits,
        "required": 3,
    }
