# SPDX-License-Identifier: GPL-3.0-or-later
"""One RAID1 explicit check. Integer clock and sector accounting. No scheduler I/O."""

from cmath import exp, pi
from collections import deque
from itertools import pairwise
from statistics import median

MIB = 1024  # KiB
BLOCK = 64
WINDOW = 128
SECOND = 1_000_000
U32 = (1 << 32) - 1


def ceildiv(n, d):
    return (n + d - 1) // d


def rate(value):
    """MiB/s input on the integer KiB/s grid. None is the native maximum."""
    if value is None:
        return 200000
    if (
        type(value) not in (int, float)
        or not 0 < value <= 4096
        or int(value * MIB) != value * MIB
    ):
        raise ValueError("positive MiB/s on KiB/s grid")
    return int(value * MIB)


def speed(done_sectors, reference_sectors, age_ticks, hz, *, fine=False):
    """md.c casts the sector delta to unsigned long before dividing by two."""
    if not 0 <= reference_sectors <= done_sectors or age_ticks < 0 or hz <= 0:
        raise ValueError("invalid mark")
    kib = ((done_sectors - reference_sectors) & U32) // 2
    if fine:
        return kib * hz // (age_ticks + 1) + 1
    return kib // (age_ticks // hz + 1) + 1


def wheel_deadline(tick, delay):
    """Linux timer.c calc_index with base clock at tick and no timer backlog."""
    granularity = 1
    while delay >= 63 * granularity:
        granularity *= 8
    return ((tick + delay) // granularity + 1) * granularity


def peak(events, width_us, column):
    """Max KiB in any (t-width, t]. Sorted fixed-size operations."""
    start = top = 0
    for end, row in enumerate(events):
        while events[start][column] <= row[column] - width_us:
            start += 1
        top = max(top, end - start + 1)
    return top * BLOCK


def simulate(
    *,
    cap=32,
    capacity=64,
    depth=31,
    variant="native",
    size=2048,
    sleep_ms=500,
    hz=100,
    cpu_us_per_mib=0,
    mark_s=3,
    cancel_us=None,
    min_kib_s=1000,
    io_depth=4,
    busy=False,
    latency_us=0,
    wake_us=0,
    changes=(),
    action="check",
    wheel=False,
    array_sectors=None,
):
    """Serial logical bandwidth, overlapping fixed latency and one CPU completion stage.

    Each event is [submission_us, completion_us, logical_KiB]. Sleeps and waits are
    disjoint *on the issuing thread*. Devices and the completion CPU can still work.
    array_sectors overrides size for arrays aligned to a 64 KiB block.
    changes is an ordered list of (absolute_us, new_cap_MiB_s) pairs.
    """
    if action != "check" or variant not in ("native", "fine", "proportional", "budget"):
        raise ValueError("unsupported operation")
    if any(
        type(x) is not int or x <= 0
        for x in (depth, size, sleep_ms, hz, mark_s, io_depth)
    ):
        raise ValueError("positive geometry required")
    if any(
        type(x) is not int or x < 0
        for x in (cpu_us_per_mib, latency_us, wake_us, min_kib_s)
    ):
        raise ValueError("negative cost")
    if cancel_us is not None and (type(cancel_us) is not int or cancel_us < 0):
        raise ValueError("invalid cancellation")
    if (
        type(wheel) is not bool
        or type(busy) is not bool
        or capacity is None
        or hz > SECOND
        or size > 16384
    ):
        raise ValueError("scenario outside domain")
    schedule = deque()
    for at, new in changes:
        if type(at) is not int or at < 0 or (schedule and at <= schedule[-1][0]):
            raise ValueError("unordered change")
        schedule.append((at, rate(new)))
    target = size * MIB
    if array_sectors is not None:
        if (
            type(array_sectors) is not int
            or array_sectors % (BLOCK * 2)
            or not 0 < array_sectors <= 16384 * MIB * 2
        ):
            raise ValueError("RAID1 length in whole blocks")
        target = array_sectors // 2
    ceiling = rate(cap)
    service = ceildiv(BLOCK * SECOND, rate(capacity))
    cpu = ceildiv(cpu_us_per_mib * BLOCK, MIB)
    now = issued = completed = 0
    latest_io = latest_cpu = 0
    waiting = deque()
    events = []
    sleeps = []
    rotations = []
    marks = [(0, 0)] * 10
    last_mark = 0
    ref_tick = ref_kib = 0
    checkpoint = updated = 0
    checks = contentions = depth_us = drain_us = checkpoints = checkpoint_us = 0
    pending_max = 0
    # Credits in KiB * HZ. One tick of initial credit plus less than one
    # control window of carry. The next 128 KiB is reserved before submission.
    unit = WINDOW * hz
    token_tick = 0
    tokens = max(ceiling, min_kib_s)
    interrupted = False

    def retire():
        nonlocal completed
        while waiting and waiting[0] <= now:
            waiting.popleft()
            completed += BLOCK

    def update():
        nonlocal tokens, ceiling, token_tick
        while schedule and schedule[0][0] <= now:
            at, ceiling = schedule.popleft()
            token_tick = at * hz // SECOND
            tokens = 0

    def suspend(until):
        nonlocal now
        start = now
        now = until + wake_us
        sleeps.append([start, now, completed, issued])
        retire()

    def cancelled():
        return cancel_us is not None and now >= cancel_us

    while issued < target:
        retire()
        if cancelled():
            interrupted = True
            break
        # resync_max is the unlimited sentinel. Checkpoint every > 1/16
        # of max_sectors or five minutes. This can drain uncompleted work.
        if (
            issued - checkpoint > target // 16
            or now * hz // SECOND - updated >= 300 * hz
        ):
            checkpoint_us += latest_cpu - now if latest_cpu > now else 0
            now = max(now, latest_cpu)
            retire()
            checkpoint = issued
            updated = now * hz // SECOND
            checkpoints += 1
        if waiting and len(waiting) >= depth:
            depth_us += waiting[0] - now
            now = waiting[0]
            retire()
        if variant == "budget" and issued % WINDOW == 0:
            while not cancelled():
                update()
                tick = now * hz // SECOND
                limit = max(ceiling, min_kib_s)
                tokens = min(limit + unit - 1, tokens + (tick - token_tick) * limit)
                token_tick = tick
                if tokens >= unit:
                    tokens -= unit
                    break
                due = tick + ceildiv(unit - tokens, limit)
                suspend(ceildiv(due * SECOND, hz))
        if cancelled():
            interrupted = True
            break
        latest_io = max(now + latency_us, latest_io) + service
        latest_cpu = max(latest_cpu, latest_io) + cpu
        waiting.append(latest_cpu)
        events.append([now, latest_cpu, BLOCK])
        pending_max = max(pending_max, len(waiting))
        issued += BLOCK
        if issued % WINDOW or issued == target:
            continue
        while not cancelled():
            update()
            tick = now * hz // SECOND
            if tick - marks[last_mark][0] >= mark_s * hz:
                last_mark = (last_mark + 1) % 10
                ref_tick, ref_kib = marks[last_mark]
                marks[last_mark] = (tick, completed)
                rotations.append([tick, completed, ref_tick, ref_kib])
            fine = variant in ("fine", "proportional")
            curr = speed(2 * completed, 2 * ref_kib, tick - ref_tick, hz, fine=fine)
            checks += 1
            if curr <= min_kib_s:
                break
            if variant != "budget" and curr > ceiling:
                if variant == "proportional":
                    # floor(K*HZ/(age+1))+1 <= limit iff age >= floor(K*HZ/limit).
                    due = ref_tick + (completed - ref_kib) * hz // max(
                        ceiling, min_kib_s
                    )
                    suspend(ceildiv(due * SECOND, hz))
                else:
                    delay = ceildiv(sleep_ms * hz, 1000)
                    if wheel:
                        suspend(ceildiv(wheel_deadline(tick, delay) * SECOND, hz))
                    else:
                        suspend(now + ceildiv(delay * SECOND, hz))
                continue
            if busy and len(waiting) >= io_depth:
                contentions += 1
                drain_us += latest_cpu - now
                now = latest_cpu
                retire()
            break
    tail = max(0, latest_cpu - now)
    now += tail
    retire()
    sleep_total = sum(end - start for start, end, *_ in sleeps)
    if (
        completed != issued
        or waiting
        or now != depth_us + drain_us + checkpoint_us + sleep_total + tail
        or (not interrupted and issued != target)
    ):
        raise ValueError("incomplete accounting")
    starts = [s[0] for i, s in enumerate(sleeps) if i == 0 or sleeps[i - 1][3] != s[3]]
    spans = [v - u for u, v in pairwise(starts)]
    return {
        "events": events,
        "rotations": rotations,
        "suspensions": sleeps,
        "summary": {
            "duration_us": now,
            "completed_KiB": completed,
            "member_KiB": 2 * completed,
            "speed_MiB_s": round(completed * SECOND / (MIB * now), 6) if now else None,
            "cpu_us": cpu * len(events),
            "checks": checks,
            "sleeps": len(sleeps),
            "sleep_us": sleep_total,
            "median_cycle_us": median(spans) if spans else None,
            "pending_max": pending_max,
            "depth_wait_us": depth_us,
            "io_drains": contentions,
            "io_wait_us": drain_us,
            "checkpoints": checkpoints,
            "checkpoint_us": checkpoint_us,
            "tail_us": tail,
            "rotations": len(rotations),
            "interrupted": interrupted,
            "completed_peak_100ms_KiB": peak(events, 100000, 1),
            "submitted_peak_100ms_KiB": peak(events, 100000, 0),
        },
    }


def harmonics(events, start_us=5 * SECOND, end_us=11 * SECOND):
    """Fixed 0.5, 1, 2 Hz phasor magnitudes. One sample per 64 KiB completed."""
    if not events or events[-1][1] < end_us:
        raise ValueError("short observation")
    times = [t / SECOND for _, t, _ in events if start_us <= t < end_us]
    if not times:
        raise ValueError("no events")
    return [
        round(abs(sum(exp(2j * pi * f * t) for t in times)) / len(times), 6)
        for f in (0.5, 1, 2)
    ]


def report():
    """Deterministic sensitivity sweep. Full traces available from simulate(**scenario)."""
    fields = [
        "speed_MiB_s",
        "completed_peak_100ms_KiB",
        "submitted_peak_100ms_KiB",
        "checks",
        "sleeps",
        "median_cycle_us",
        "io_drains",
        "checkpoint_us",
        "cpu_us",
    ]

    def compact(**options):
        study = simulate(**options)
        summary = study["summary"]
        return [summary[key] for key in fields]

    base = {"size": 1536, "capacity": 96, "cap": 32}
    alternatives = {
        "native": {},
        "short100": {"sleep_ms": 100},
        "short250": {"sleep_ms": 250},
        "long750": {"sleep_ms": 750},
        "fine": {"variant": "fine"},
        "fine100": {"variant": "fine", "sleep_ms": 100},
        "proportional": {"variant": "proportional"},
        "budget": {"variant": "budget"},
        "budget_wake2ms": {"variant": "budget", "wake_us": 2000},
        "wheel": {"wheel": True},
        "mark1": {"mark_s": 1},
        "mark9": {"mark_s": 9},
        "busy_d1": {"io_depth": 1, "busy": True, "latency_us": 1000},
        "busy_d4": {"io_depth": 4, "busy": True, "latency_us": 1000},
        "busy_d16": {"io_depth": 16, "busy": True, "latency_us": 1000},
        "limited_queue": {"depth": 4, "latency_us": 1000},
        "cpu20ms": {"cpu_us_per_mib": 20000},
    }
    sweep = {
        name: compact(**base, **scenario) for name, scenario in alternatives.items()
    }
    grid = []
    for capacity in (10, 30, 64, 96):
        for cap in (8, 16, 24, 32, None):
            native, budget = (
                compact(size=512, cap=cap, capacity=capacity, variant=v)
                for v in ("native", "budget")
            )
            grid.append([capacity, cap, *native[:2], native[4], *budget[:2], budget[4]])
    boundary = []
    for sectors in (1048448, 1048576, 2097152):
        for millis in (100, 250, 500, 750):
            study = simulate(
                capacity=96, array_sectors=sectors, sleep_ms=millis, wheel=True
            )
            boundary.append(
                [
                    sectors,
                    millis,
                    study["suspensions"][0],
                    study["summary"]["checkpoint_us"],
                    study["summary"]["median_cycle_us"],
                ]
            )
    observations = []
    for capacity in (30, 48, 64, 96, 128):
        for profile in ("native", "short100", "fine", "fine100", "budget"):
            study = simulate(
                capacity=capacity,
                array_sectors=1048448,
                wheel=True,
                **alternatives[profile],
            )
            observations.append([capacity, profile, *harmonics(study["events"])])
    return {
        "harmonics_columns": ["capacity", "profile", "f0.5", "f1", "f2"],
        "harmonics": observations,
        "schema": "sim08-governor-v1",
        "fit_allowed": False,
        "base": base,
        "columns": fields,
        "overrides": alternatives,
        "results": sweep,
        "grid_size_MiB": 512,
        "grid_columns": [
            "capacity",
            "cap",
            "native_MiB_s",
            "native_peak_KiB_100ms",
            "native_sleeps",
            "budget_MiB_s",
            "budget_peak_KiB_100ms",
            "budget_sleeps",
        ],
        "grid": grid,
        "wheel_columns": [
            "array_sectors",
            "msleep_ms",
            "first_wait_us_us_KiB_KiB",
            "checkpoint_us",
            "median_cycle_us",
        ],
        "wheel_capacity_MiB_s": 96,
        "wheel": boundary,
    }


if __name__ == "__main__":
    import json

    print(json.dumps(report(), ensure_ascii=False, sort_keys=True))
