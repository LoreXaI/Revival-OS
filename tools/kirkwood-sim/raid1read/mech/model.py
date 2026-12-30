# SPDX-License-Identifier: GPL-3.0-or-later
"""Bounded file read front, FIFO disks and shared completion resources. Integer ns and KiB."""

from collections import deque
from dataclasses import dataclass
from heapq import heappop, heappush
from itertools import count

from core.lab import costs, percentile

M = 1024
MS = 1_000_000
SECOND = 1000 * MS


@dataclass(frozen=True)
class Case:
    size: int = 264 * M
    stop: int = 0
    window: int = 8 * M
    demand: int = 32 * M
    memory: int = 32 * M
    region: int = 4 * M
    request: int = 128
    qd: int = 4
    policy: str = "region"
    rates: tuple = (80, 80)
    seek_ms: int = 6
    rotation_ms: int = 4
    setup_us: int = 30
    zone_pct: int = 100
    cache: int = 0
    extent: int = 0
    gap: int = 0
    origin: int = 0
    outage_ms: int = 0
    reader: int = 110
    network: int = 111
    bus: int = 192
    cpu_us_MiB: int = 4000
    extra_cpu_us: int = 1
    pause_ms: int = 0
    background: str = ""
    warm: bool = False
    grow: bool = False
    blocked: bool = False
    priority: bool = False
    dma_after: bool = False
    publication: int = 256
    publication_us: int = 0
    pressure_after: int = 0
    pressure_to: int = 256
    seek_after: int = 0
    seek_jump: int = 0

    def validate(self):
        if self.policy not in (
            "single",
            "region",
            "logical",
            "weighted",
            "queue",
            "zload",
            "target",
        ):
            raise ValueError("policy")
        if self.background not in ("", "probe", "write", "scan"):
            raise ValueError("background")
        if not 2 <= len(self.rates) <= 4 or not 1 <= self.qd <= 31:
            raise ValueError("copy count or tags")
        if min(*self.rates, self.network, self.bus, self.reader, self.zone_pct) <= 0:
            raise ValueError("capacity")
        if not M <= (self.stop or self.size) <= self.size:
            raise ValueError("file length")
        if (
            self.publication < 4
            or self.request > M
            or min(
                self.window,
                self.demand,
                self.memory,
                self.request,
                self.region,
                self.pressure_to,
            )
            < 4
        ):
            raise ValueError("empty horizon")
        if any(
            v < 0 or v % 4
            for v in (
                self.request,
                self.region,
                self.size,
                self.stop,
                self.publication,
                self.window,
                self.demand,
                self.memory,
                self.origin,
                self.extent,
                self.gap,
                self.cache,
                self.pressure_after,
                self.pressure_to,
                self.seek_after,
                self.seek_jump,
            )
        ):
            raise ValueError("expected nonnegative 4-KiB multiples")
        if (
            min(
                self.publication_us,
                self.rotation_ms,
                self.seek_ms,
                self.setup_us,
                self.outage_ms,
                self.cpu_us_MiB,
                self.extra_cpu_us,
                self.pause_ms,
            )
            < 0
        ):
            raise ValueError("negative cost")


@dataclass
class IO:
    offset: int
    lba: int
    length: int
    disk: int
    issue: int
    start: int = 0
    media_end: int = 0
    done: int = 0
    consume: int = 0


def duration(kib, rate):
    return (kib * SECOND + rate * M - 1) // (rate * M)


def run(c, trace=None):
    """Output service metrics. Optional trace gets one record per main file command."""
    c.validate()
    profile = costs("mid")
    # CPU retirement hypothesis, one command per IRQ. No second charge for QK-01.
    irq = (
        profile["irq_entry"]
        + profile["sata_isr"]
        + profile["retire"]
        + 2 * profile["read_mmio"]
        + profile["write_mmio"]
    )
    deferred = profile["deferred"]
    limit = c.stop or c.size
    n = len(c.rates)
    cap = min(c.window, c.demand, c.memory)
    policy = c.policy
    if c.blocked or (
        policy == "target" and (min(c.reader, c.network) <= c.rates[0] or c.background)
    ):
        policy = "single"
        cap = min(cap, 1024)
    horizon = min(256, cap) if c.grow else cap
    step = min(c.request, horizon)
    sizes = [
        max(step, round(c.region * r * n / sum(c.rates) / step) * step) for r in c.rates
    ]
    queues = [deque() for _ in range(n)]
    previous = [None] * n
    planned = [None] * n
    active = [False] * n
    tags = [0] * n
    peaks = [0] * n
    sectors = [0] * n
    seeks = [0] * n
    distance = [0] * n
    service = [0] * n
    commands = [0] * n
    ready = {}
    events = []
    order = count()
    rival = []
    now = front = consumed = issued = buffered = 0
    media_overlap = queue_overlap = data_overlap = parallel_backlog = 0
    streaming = 0
    pressure_at = reclaimed_at = None
    pending_at_stop = 0
    peak_ready = peak_pending = peak_ahead = 0
    bus_free = cpu_free = bus_cost = retired = 0
    busy = False
    gaps = []
    first_other = None
    last_mib = worker = control = waiting = max_wait = end = 0
    delivered = []
    region_end = owner = 0
    outage = False

    def schedule(at, callback, *args):
        heappush(events, (at, next(order), callback, args))

    def select(pos, lba):
        nonlocal region_end, owner
        if policy == "single":
            return 0, c.size
        if policy in ("region", "target", "logical"):
            address = pos if policy == "logical" else lba
            return (address // c.region) % n, c.region - address % c.region
        if policy == "weighted":
            if pos == region_end:
                owner = 0 if not pos else (owner + 1) % n
                region_end += sizes[owner]
            return owner, region_end - pos

        def penalty(d):
            if policy == "queue" or planned[d] in (None, lba):
                return 0
            return 2 if abs(planned[d] - lba) < M else 5

        disk = min(range(n), key=lambda d: (len(queues[d]) + tags[d] + penalty(d), d))
        return disk, c.size

    def submit(io):
        d = io.disk
        if c.priority and io.offset < 0:
            queues[d].insert(sum(j.offset < 0 for j in queues[d]), io)
        else:
            queues[d].append(io)
        planned[d] = io.lba + io.length
        launch(d)

    def stream():
        nonlocal streaming
        streaming += 1

    def launch(d):
        nonlocal outage
        if active[d] or tags[d] >= c.qd or not queues[d]:
            return
        io = queues[d].popleft()
        tags[d] += 1
        peaks[d] = max(tags[d], peaks[d])
        active[d] = True
        io.start = now
        jump = 0 if previous[d] is None else io.lba - previous[d]
        distance[d] += abs(jump)
        previous[d] = io.lba + io.length
        skip = 0
        delay = c.setup_us * 1000
        if 0 < jump <= c.cache:
            skip = jump
        elif jump:
            seeks[d] += 1
            delay += (c.seek_ms + c.rotation_ms) * MS
        if c.outage_ms and d == 1 and not outage and io.offset >= c.size // 3:
            delay += c.outage_ms * MS
            outage = True
        speed = c.rates[d]
        if io.lba >= c.origin + c.size // 2:
            speed = max(1, speed * c.zone_pct // 100)
        io.media_end = now + delay + duration(io.length + skip, speed)
        service[d] += io.media_end - now
        dma = duration(io.length, c.bus)
        # Last part of the transfer can overlap the media read.
        release_dma = (
            io.media_end if c.dma_after else max(now + delay, io.media_end - dma)
        )
        schedule(release_dma, transfer, io, dma)
        schedule(now + delay + duration(skip, speed), stream)
        schedule(io.media_end, release, d)

    def release(d):
        nonlocal streaming
        streaming -= 1
        active[d] = False
        launch(d)

    def transfer(io, dma):
        nonlocal bus_free, bus_cost
        bus_free = max(now, bus_free) + dma
        bus_cost += dma
        schedule(bus_free, interrupt, io)

    def interrupt(io):
        nonlocal cpu_free, retired, control
        extra = c.extra_cpu_us * 1000 if policy != "single" and io.offset >= 0 else 0
        control += extra
        retired += 1
        cpu_free = max(now, cpu_free) + irq + deferred + extra
        schedule(cpu_free, complete, io)

    def complete(io):
        nonlocal buffered, peak_ready, first_other
        if io.disk >= 0:
            tags[io.disk] -= 1
            launch(io.disk)
        io.done = now
        if io.offset < 0:
            rival.append(now - io.issue)
            return
        if first_other is None and io.disk > 0:
            first_other = [io.offset, io.offset - consumed, now]
        ready[io.offset] = io
        buffered += io.length
        peak_ready = max(peak_ready, buffered)
        pull()

    def fill():
        nonlocal issued, peak_ahead, peak_pending, reclaimed_at
        if (
            pressure_at is not None
            and reclaimed_at is None
            and issued - front <= horizon
        ):
            reclaimed_at = now
        while issued < c.size and issued - front < horizon:
            lba = c.origin + issued + (issued // c.extent * c.gap if c.extent else 0)
            if c.seek_after and issued >= c.seek_after:
                lba += c.seek_jump
            d, span = select(issued, lba)
            # Do not split a command merely to fill the final few KiB of a window.
            length = min(step, span, c.size - issued, 64 * M - lba % (64 * M))
            if issued < c.seek_after:
                length = min(length, c.seek_after - issued)
            if c.extent:
                length = min(length, c.extent - issued % c.extent)
            if issued - front + length > horizon:
                break
            io = IO(issued, lba, length, -1 if c.warm else d, now)
            issued += length
            if trace is not None:
                trace.append(io)
            if c.warm:
                schedule(now, complete, io)
            else:
                commands[d] += 1
                sectors[d] += length * 2
                submit(io)
            peak_ahead = max(peak_ahead, issued - front)
            peak_pending = max(peak_pending, issued - front - buffered)

    def pull():
        nonlocal front, buffered, busy, cpu_free, worker, waiting, max_wait
        if busy or front >= limit or front not in ready:
            return
        io = ready.pop(front)
        missed = max(0, now - waiting)
        max_wait = max(max_wait, missed)
        gaps.append(missed)
        busy = True
        size = min(io.length, limit - front)
        buffered -= io.length
        front += size
        task = c.cpu_us_MiB * 1000 * size // M
        worker += task
        cpu_free = max(now, cpu_free) + task
        schedule(
            max(cpu_free, now + duration(size, min(c.reader, c.network))), consume, io
        )
        if front < limit:
            fill()

    def resume():
        nonlocal busy, waiting
        waiting = now
        busy = False
        pull()

    def consume(io):
        nonlocal \
            consumed, \
            last_mib, \
            end, \
            horizon, \
            pressure_at, \
            cap, \
            step, \
            pending_at_stop
        io.consume = now
        consumed = front
        while (len(delivered) + 1) * M <= consumed:
            delivered.append(now - last_mib)
            last_mib = now
        if consumed >= limit:
            end = now
            pending_at_stop = issued - front - buffered
            return
        if c.pressure_after and consumed >= c.pressure_after and pressure_at is None:
            pressure_at = now
            cap = min(cap, c.pressure_to)
            horizon = min(cap, horizon)
            step = min(step, horizon)
            fill()
        if c.grow and consumed % M == 0 and horizon < cap:
            horizon = min(
                cap, horizon * 2 if horizon < M else horizon + max(4, horizon // 32 * 4)
            )
            fill()
        pause = c.pause_ms * MS if consumed % (4 * M) == 0 else 0
        # Publication boundaries are observed on completion of each received chunk.
        boundaries = consumed // c.publication - (consumed - io.length) // c.publication
        pause += boundaries * c.publication_us * 1000
        schedule(now + pause, resume)

    def competing(index):
        if c.background == "write":
            for d in range(n):
                submit(IO(-1, 32 * 1024 * M + index * 128, 128, d, now))
        else:
            submit(
                IO(
                    -1,
                    32 * 1024 * M + index * 128,
                    128 if c.background == "scan" else 4,
                    0,
                    now,
                )
            )

    fill()
    if c.background:
        for index in range(16):
            schedule((50 + index * 100) * MS, competing, index)
    while events:
        time, _, callback, args = heappop(events)
        if not end:
            elapsed = time - now
            if streaming >= 2:
                data_overlap += elapsed
            if sum(bool(q) or k > 0 for q, k in zip(queues, tags)) >= 2:
                parallel_backlog += elapsed
            if sum(active) >= 2:
                media_overlap += elapsed
            if sum(k > 0 for k in tags) >= 2:
                queue_overlap += elapsed
        now = time
        callback(*args)

    if (
        consumed != limit
        or not end
        or buffered + front > issued
        or any(tags)
        or any(queues)
        or not data_overlap <= media_overlap <= queue_overlap <= parallel_backlog <= end
        or issued > min(c.size, limit + min(c.window, c.demand, c.memory))
    ):
        raise RuntimeError("unclosed stream")
    if not c.warm and sum(sectors) != issued * 2:
        raise RuntimeError("non-conservative sector map")
    if any(active) or streaming or cpu_free > now or bus_free > now:
        raise RuntimeError("unclosed resources")
    total = sum(commands)
    cpu = worker + control + retired * (irq + deferred)
    if cpu > now or bus_cost > now:
        raise RuntimeError("resource overcommit")
    return {
        "MiB_s": round(limit * SECOND / M / end, 4),
        "first_us": delivered[0] // 1000,
        "gaps_us": [percentile(delivered, p) // 1000 for p in (50, 95, 99, 100)],
        "end_ns": end,
        "drain_ns": now - end,
        "cpu_ns": cpu,
        "cpu_us_MiB": cpu * M // (1000 * limit),
        "worker_ns": worker,
        "irq_ns": retired * irq,
        "deferred_ns": deferred * retired,
        "control_ns": control,
        "irq_count": retired,
        "bus_ns": bus_cost,
        "commands": commands,
        "sectors": sectors,
        "service_ns": service,
        "seek": seeks,
        "jump_KiB": distance,
        "tags": peaks,
        "issued_KiB": issued,
        "waste_KiB": issued - limit,
        "ahead_KiB": peak_ahead,
        "ready_KiB": peak_ready,
        "pending_KiB": peak_pending,
        "mean_request_KiB": round(issued / total, 3) if total else None,
        "queue_ppm": queue_overlap * SECOND // (1000 * end),
        "overlap_ppm": media_overlap * SECOND // (1000 * end),
        "data_overlap_ppm": data_overlap * MS // end,
        "backlog_ppm": parallel_backlog * MS // end,
        "pending_at_stop_KiB": pending_at_stop,
        "shrink_ns": reclaimed_at - pressure_at if reclaimed_at is not None else None,
        "stall_ns": sum(gaps),
        "max_wait_ns": max_wait,
        "second": first_other,
        "rival_n": len(rival),
        "rival_p95_ns": percentile(rival),
    }
