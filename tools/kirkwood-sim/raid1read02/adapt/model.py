# SPDX-License-Identifier: GPL-3.0-or-later
"""Cold streams, FIFO media, concurrent work and integer control limits. KiB, ns."""
from collections import deque
from dataclasses import dataclass, field, replace
from heapq import heappop, heappush
from itertools import count

from core.lab import costs, percentile
from raid1read.mech.model import Case, IO, M, MS, SECOND, duration

from .control import Bounds, Control, STATIC, REGION, STEP


@dataclass(frozen=True)
class Scenario:
    size: int = 264 * M
    stop: int = 0
    budget: int = 8 * M
    demand: int = 32 * M
    rates: tuple = (80, 80)
    seek_ms: int = 6
    rotation_ms: int = 4
    setup_us: int = 30
    zone_pct: int = 100
    extent: int = 0
    gap: int = 0
    reader: int = 110
    network: int = 111
    cpu_us_MiB: int = 4000
    bus: int = 192
    qd: int = 4
    ssd: bool = False
    target_ms: int = 32
    seek_at: int = 0
    pause_ms: int = 0
    outage_ms: int = 0
    tick_us: int = 2
    probe: bool = False
    second: int = 0
    priority: bool = False
    max_command: int = STEP
    # (absolute ms, per-stream KiB, aggregate KiB, dual allowed, cut)
    instructions: tuple = ()

    def mechanics(self):
        c = Case(size=self.size, stop=self.stop, demand=self.demand, memory=self.budget,
                 rates=self.rates, seek_ms=self.seek_ms, rotation_ms=self.rotation_ms,
                 setup_us=self.setup_us, zone_pct=self.zone_pct, extent=self.extent,
                 gap=self.gap, reader=self.reader, network=self.network,
                 cpu_us_MiB=self.cpu_us_MiB, bus=self.bus, qd=self.qd,
                 pause_ms=self.pause_ms, outage_ms=self.outage_ms,
                 priority=self.priority, request=self.max_command)
        c.validate()
        if (min(self.budget, self.demand) < STEP or self.budget < 2 * STEP
                or self.max_command not in (STEP, 256, 512, M)
                or self.size % M or self.stop % M or self.second % M
                or self.seek_at % M or self.extent % M or self.gap % M
                or min(self.second, self.seek_at, self.tick_us) < 0):
            raise ValueError("geometry")
        last = -1
        for t, *args in self.instructions:
            if (type(t) is not int or t <= last or t % 250 or len(args) != 4
                    or Bounds(*args).total < 2 * STEP):
                raise ValueError("low frequency instructions")
            last = t
        return c


@dataclass
class Reader:
    ctl: Control
    stop: int
    speed: int
    origin: int
    start: int
    issued: int = 0
    front: int = 0
    sent: int = 0
    in_flight: int = 0
    end: int = 0
    waste: int = 0
    generation: int = 0
    busy: bool = False
    waiting: int = 0
    starved: int = 0
    total_wait: int = 0
    changes: int = 0
    reversals: int = 0
    direction: int = 0
    last_cap: int = 0
    dual: bool = False
    peak: int = 0
    ready: dict = field(default_factory=dict)
    gaps: list = field(default_factory=list)
    levels: list = field(default_factory=list)

    @property
    def held(self):
        return self.issued - self.front + self.in_flight


class Replay:
    def __init__(self, policy, cfg, trace=None):
        self.cfg = cfg
        self.c = c = cfg.mechanics()
        self.bounds = Bounds(total=cfg.budget)
        self.trace = trace
        self.readers = [Reader(Control(policy, c.size, cfg.ssd, cfg.target_ms),
                               c.stop or c.size, c.reader, 0, 0)]
        self.count = count()
        self.events = []
        self.now = self.cpu = self.bus = self.bus_ns = 0
        self.cpu_ns = self.irq_ns = self.control_ns = 0
        self.joint = self.peak = self.peak_ready = self.peak_pending = 0
        self.outage = False
        self.rival = []
        self.pressure_until = 0
        self.transitions = []
        self.dual_commands = self.retired = self.dual_pending = 0
        n = len(c.rates)
        self.active = [False] * n
        self.tags = [0] * n
        self.prev = [None] * n
        self.queues = [deque() for _ in range(n)]
        self.sectors = [0] * n
        self.commands = [0] * n
        self.seeks = [0] * n
        p = costs("mid")
        self.price = (p["irq_entry"] + p["sata_isr"] + p["retire"] +
                      2 * p["read_mmio"] + p["write_mmio"] + p["deferred"])

    def schedule(self, at, func, *args):
        heappush(self.events, (at, next(self.count), func, args))

    def charge(self, cost):
        self.cpu = max(self.now, self.cpu) + cost
        self.cpu_ns += cost

    def submit(self, io, reader, dual=False):
        if self.trace is not None:
            self.trace.append((io, self.readers.index(reader) if reader else -1, dual))
        d = io.disk
        item = io, reader, reader.generation if reader else 0, dual
        if reader is None and self.c.priority:
            self.queues[d].insert(sum(x[1] is None for x in self.queues[d]), item)
        else:
            self.queues[d].append(item)
        self.launch(d)

    def launch(self, d):
        c = self.c
        if self.active[d] or self.tags[d] >= c.qd or not self.queues[d]:
            return
        event = self.queues[d].popleft()
        io = event[0]
        self.active[d] = True
        self.tags[d] += 1
        io.start = self.now
        delay = c.setup_us * 1000
        if self.prev[d] not in (None, io.lba):
            self.seeks[d] += 1
            delay += (c.seek_ms + c.rotation_ms) * MS
        self.prev[d] = io.lba + io.length
        if c.outage_ms and d == 1 and not self.outage and io.offset >= c.size // 3:
            delay += c.outage_ms * MS
            self.outage = True
        speed = c.rates[d]
        if io.lba >= c.size // 2:
            speed = max(1, speed * c.zone_pct // 100)
        io.media_end = self.now + delay + duration(io.length, speed)
        dma = duration(io.length, c.bus)
        self.schedule(max(self.now + delay, io.media_end - dma), self.transfer, event, dma)
        self.schedule(io.media_end, self.release, d)

    def release(self, d):
        self.active[d] = False
        self.launch(d)

    def transfer(self, event, dma):
        self.bus = max(self.now, self.bus) + dma
        self.bus_ns += dma
        self.schedule(self.bus, self.interrupt, event)

    def interrupt(self, event):
        extra = self.c.extra_cpu_us * 1000 if event[3] else 0
        self.control_ns += extra
        self.irq_ns += self.price
        self.retired += 1
        self.charge(self.price + extra)
        self.schedule(self.cpu, self.complete, event)

    def complete(self, event):
        io, r, generation, _ = event
        self.tags[io.disk] -= 1
        self.dual_pending -= int(event[3])
        if self.transitions and not self.dual_pending:
            row = self.transitions[-1]
            if row[-1] is None:
                row[-1] = self.now - row[0]
        self.launch(io.disk)
        io.done = self.now
        if r is None:
            self.rival.append(self.now - io.issue)
        elif generation != r.generation:
            r.in_flight -= io.length
            self.fill()
        else:
            r.ready[io.offset] = io
            self.peak_ready = max(self.peak_ready, sum(
                x.length for s in self.readers for x in s.ready.values()))
            self.pull(r)

    def held(self):
        return sum(r.held for r in self.readers)

    def fill(self):
        active = [r for r in self.readers if not r.end and r.front < r.stop]
        count_active = max(1, len(active))
        total = min(self.cfg.budget, self.bounds.total)
        fair = min(self.bounds.per_stream, self.c.demand, total // count_active)
        bounds = replace(self.bounds, total=total, per_stream=fair)
        contention = count_active > 1 or self.now < self.pressure_until
        held = self.held()
        if self.transitions:
            row = self.transitions[-1]
            cap = STEP if bounds.cut else self.bounds.per_stream
            if row[3] is None and held <= row[2] and all(r.held <= cap for r in self.readers):
                row[3] = self.now - row[0]
        for r in active:
            cap, dual = r.ctl.choose(bounds, contention)
            pinned = (r.ctl.name in ("PIN", "PIN512") and r is not self.readers[0]
                      and bool(bounds.cooperate))
            dual = dual or pinned
            cap = cap // STEP * STEP
            if (cap, dual) != (r.last_cap, r.dual):
                if r.last_cap:
                    r.changes += 1
                    sign = (cap > r.last_cap) - (cap < r.last_cap)
                    if sign:
                        r.reversals += int(sign * r.direction < 0)
                        r.direction = sign
                r.levels.append([self.now, r.front, cap, int(dual)])
                r.last_cap, r.dual = cap, dual
            while r.issued < r.ctl.size:
                room = min(cap - r.held, total - held)
                if room < STEP:
                    break
                pos = r.issued
                c = self.c
                lba = r.origin + pos + (pos // c.extent * c.gap if c.extent else 0)
                d = (lba // REGION) % len(c.rates) if dual else 0
                if pinned:
                    d = 1
                length = min(room // STEP * STEP, c.request, M - pos % M,
                             REGION - lba % REGION)
                io = IO(pos, lba, length, d, self.now)
                self.dual_commands += int(dual)
                self.dual_pending += int(dual)
                self.sectors[d] += length * 2
                self.commands[d] += 1
                r.issued += length
                r.sent += length
                held += length
                r.peak = max(r.peak, r.held)
                self.peak = max(self.peak, held)
                if held > total or r.held > cap:
                    raise RuntimeError("new work beyond cap")
                self.submit(io, r, dual)
        ready = sum(io.length for r in self.readers for io in r.ready.values())
        self.peak_pending = max(self.peak_pending, held - ready)

    def pull(self, r):
        if r.busy or r.front >= r.stop or r.front not in r.ready:
            return
        io = r.ready.pop(r.front)
        missed = self.now - r.waiting
        r.starved += missed
        r.total_wait += missed
        r.busy = True
        r.front += io.length
        self.charge(self.c.cpu_us_MiB * 1000 * io.length // M)
        self.schedule(max(self.cpu, self.now + duration(io.length, min(r.speed, self.c.network))),
                      self.consume, r, io)
        self.fill()

    def invalidate(self, r):
        r.generation += 1
        r.waste += r.issued - r.front
        r.in_flight += r.issued - r.front - sum(i.length for i in r.ready.values())
        r.issued = r.front
        r.ready.clear()

    def consume(self, r, io):
        io.consume = self.now
        if r.front % M == 0:
            r.gaps.append(self.now - r.ctl.last)
            r.ctl.tick(self.now, r.starved)
            r.starved = 0
            if r.front == r.stop:
                r.end = self.now
                self.invalidate(r)
                self.fill()
                return
            if r.ctl.name not in STATIC:
                cost = self.cfg.tick_us * 1000
                self.control_ns += cost
                self.charge(cost)
            if r is self.readers[0] and self.cfg.seek_at == r.front:
                self.invalidate(r)
                r.origin += 2048 * M
                r.ctl.reset(self.now)
            self.fill()
        pause = self.c.pause_ms * MS if r.front % (4 * M) == 0 else 0
        self.schedule(self.now + pause, self.resume, r)

    def resume(self, r):
        r.waiting = self.now
        r.busy = False
        self.pull(r)

    def probe(self, i):
        self.pressure_until = self.now + 200 * MS
        self.submit(IO(-1, 32768 * M + i * STEP, 4, 0, self.now), None)
        self.fill()

    def add_reader(self):
        c = self.cfg
        ctl = Control(self.readers[0].ctl.name, c.second, c.ssd, c.target_ms)
        ctl.reset(self.now)
        self.readers.append(Reader(ctl, c.second, 35, 4096 * M, self.now, waiting=self.now))
        self.fill()

    def instruct(self, limit):
        self.bounds = limit
        n = sum(not r.end for r in self.readers)
        target = min(limit.total, self.cfg.budget, n * (STEP if limit.cut else limit.per_stream))
        # No revocation. A superseded target retains null if it was never met.
        ready = sum(io.length for r in self.readers for io in r.ready.values())
        wait = None if self.dual_pending and not limit.cooperate else 0
        self.transitions.append([self.now, self.held(), target, None, ready, wait])
        self.fill()

    def run(self):
        if self.cfg.probe:
            for i in range(16):
                self.schedule((500 + 100 * i) * MS, self.probe, i)
        if self.cfg.second:
            self.schedule(500 * MS, self.add_reader)
        for t, *args in self.cfg.instructions:
            self.schedule(t * MS, self.instruct, Bounds(*args))
        while self.events and not self.events[0][0]:
            _, _, f, args = heappop(self.events)
            f(*args)
        self.fill()
        while self.events:
            t, _, f, args = heappop(self.events)
            if sum(self.active) >= 2 and not self.readers[0].end:
                self.joint += t - self.now
            self.now = t
            f(*args)
        if self.dual_pending or any(self.tags) or any(self.queues) or any(self.active):
            raise RuntimeError("undrained")
        if (sum(self.sectors) != 2 * sum(r.sent for r in self.readers)
                or self.retired != sum(self.commands) + len(self.rival)
                or max(self.bus_ns, self.cpu_ns, self.cpu, self.bus) > self.now):
            raise RuntimeError("non-conservative")
        for r in self.readers:
            if (not r.end or r.front != r.stop or r.sent != r.stop + r.waste
                    or r.held or r.ready or sum(r.gaps) != r.end - r.start):
                raise RuntimeError("unclosed stream")
        return self.report()

    def report(self):
        r, *others = self.readers
        useful = sum(x.stop for x in self.readers)
        end = max(x.end for x in self.readers)
        peer = others[0] if others else None
        return dict(
            MiB_s=round(r.stop * SECOND / M / r.end, 4),
            aggregate_MiB_s=round(useful * SECOND / M / end, 4),
            end_ns=r.end, drain_ns=self.now - end, first_us=r.gaps[0] // 1000,
            p95_us=percentile(r.gaps) // 1000, max_us=max(r.gaps) // 1000,
            stall_ns=r.total_wait, cpu_ns=self.cpu_ns, irq_deferred_ns=self.irq_ns,
            control_ns=self.control_ns, cpu_us_MiB=self.cpu_ns * M // (1000 * useful),
            sectors=self.sectors, commands=self.commands, seeks=self.seeks,
            dual_commands=self.dual_commands, joint_ns=self.joint,
            peak_KiB=self.peak, peak_ready_KiB=self.peak_ready, pending_KiB=self.peak_pending,
            primary_peak_KiB=r.peak, waste_KiB=r.waste,
            changes=r.changes, reversals=r.reversals, transitions=self.transitions,
            probe_p95_ns=percentile(self.rival), probe_max_ns=max(self.rival, default=None),
            second_p95_ns=percentile(peer.gaps) if peer else None,
            second_duration_ns=peer.end-peer.start if peer else None,
        )
