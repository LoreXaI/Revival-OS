# SPDX-License-Identifier: GPL-3.0-or-later
"""Deferred RAID5 check P on MEM-03's SIM-05 core. All times are integer ns."""
from collections import Counter, deque
from dataclasses import dataclass, replace
from math import ceil

from mem03.check_p import PERIOD
from mem03.model import Core, Slice, split
from ram.study import check

BUDGET = 32_000
TICK = 10_000_000


@dataclass(frozen=True)
class Policy:
    q: int = 1
    batch: int = 1
    wait: int = 0
    early: bool = False
    collect: bool = False

    def __post_init__(self):
        check(self.q in (1, 2) and self.batch in (1, 2, 4, 8)
              and self.wait in (0, PERIOD, TICK) and (not self.wait or self.batch > 1),
              "unsupported notification geometry")


@dataclass(frozen=True)
class Costs:
    share: int = 10
    scan: int = 4000
    shared: int = 50
    queue: int = 500
    timer: int = 1000
    cache: int = 0
    pressure: int = 0
    extra: int = 5000
    omit_residual: bool = False

    @property
    def wake(self):
        return self.extra*self.shared//100


@dataclass(frozen=True)
class Stream:
    stripes: tuple
    arrivals: tuple
    app_cost: int
    cesa: tuple
    ramp: bool = False


def rank(values, pct):
    return sorted(values)[ceil(len(values)*pct/100)-1] if values else 0


class Check:
    """One MD input stream. Distinguish reservations, outstanding HW and held pages."""
    def __init__(self, stream, costs, policy, cpu, dma, control=None, trace=False):
        self.c = Core()
        self.s, self.k, self.p = stream, costs, policy
        self.mode = control
        self.serial = {"busy": round(dma["wall_ns"]), "scalar": round(cpu["wall_ns"]),
                       "fast": round(cpu["wall_ns"]/2)}
        self.trace = [] if trace else None
        self.n = len(stream.stripes)
        self.paths = [split(dma, costs.share, costs.pressure if (not stream.ramp or
                            i >= self.n//2) else 0) for i in range(self.n)]
        if costs.omit_residual:
            # Optimistic sensitivity only. Retain all measured unmap time.
            unmap = round(dma["phases_ns"]["unmap_ns"])
            self.paths = [replace(p, reclaim=unmap) for p in self.paths]
        self.inbox, self.ready, self.pending = deque(), deque(), deque()
        self.held, self.credits, self.active = set(), set(), set()
        self.tasklet = False
        self.working = self.irq_pending = False
        self.armed = None
        self.engine_end = 0
        self.m = Counter()
        self.finish, self.responses, self.waits, self.background = [], [], [], []
        self.groups = Counter()
        self.all_cpu = Counter()

    def event(self, i, name):
        if self.trace is not None:
            self.trace.append((self.c.now, i, name))

    def charge(self, key, time):
        self.all_cpu[key] += time
        return time

    def job(self, key, context, duration, done):
        self.charge(key, duration)
        self.c.submit(key, context, lambda: Slice(duration, duration if context == "irq" else 0, done))

    def arrive(self, i):
        self.inbox.append(i)
        self.refill()

    def refill(self):
        while self.inbox and len(self.credits) < (1 if self.mode else self.p.q) and len(self.held) < 8:
            i = self.inbox.popleft()
            self.held.add(i)
            self.credits.add(i)
            self.m["peak_held"] = max(self.m["peak_held"], len(self.held))
            if self.mode:
                # Serial consumption proxy includes polling/cleanup for busy.
                self.job("control", "task", self.serial[self.mode]+self.k.scan,
                         lambda i=i: self.retire([i]))
            else:
                self.job("submit", "task", self.paths[i].submit, lambda i=i: self.submit(i))

    def submit(self, i):
        self.event(i, "submitted")
        self.active.add(i)
        self.m["peak_q"] = max(self.m["peak_q"], len(self.active))
        start = max(self.c.now, self.engine_end)
        self.m["channel_wait"] += start-self.c.now
        self.engine_end = start+self.paths[i].engine

        def begin():
            check(not self.c.running_device, "engine overlap")
            self.c.running_device = True
            self.event(i, "engine")
        self.c.at(start, "engine", begin)
        self.c.at(self.engine_end, "complete", lambda: self.hw(i))

    def hw(self, i):
        self.active.remove(i)
        self.c.running_device = False
        self.event(i, "done")
        self.pending.append(i)
        if not self.p.collect or not self.irq_pending:
            self.irq_pending = True
            self.c.submit("irq", "irq", self.interrupt)

    def interrupt(self):
        # Driver sensitivity: one pending cause, snapshot at dispatch, no EOC trick.
        self.irq_pending = False
        first = self.pending[0]
        self.m["irqs"] += 1
        irq = self.charge("irq", self.paths[first].callback//2)

        def schedule():
            if not self.p.collect:
                self.cleanup([self.pending.popleft()])
            elif not self.tasklet:
                self.tasklet = True
                def collect():
                    self.tasklet = False
                    batch = list(self.pending)
                    self.pending.clear()
                    self.cleanup(batch)
                    return Slice(0, 0, lambda: None)
                self.c.submit("snapshot", "deferred", collect)
        return Slice(irq, irq, schedule)

    def cleanup(self, batch):
        check(batch, "empty cleanup")
        self.m["cleanups"] += 1
        self.m["peak_cleanup"] = max(self.m["peak_cleanup"], len(batch))
        for i in batch:
            path = self.paths[i]
            callback = self.charge("callback", path.callback-path.callback//2)
            release = self.charge("release", path.reclaim)
            queue = self.charge("queue", self.k.queue)
            self.c.submit("cleanup", "deferred", lambda i=i, d=callback+release+queue:
                          Slice(d, 0, lambda: self.publish(i)))

    def publish(self, i):
        # Performance path: submitter returned, descriptor release + visibility
        # complete before enqueue. Inline and racing orders in multi_lifetime.
        self.event(i, "released_callback")
        self.m["callbacks"] += 1
        self.ready.append(i)
        self.m["peak_ready"] = max(self.m["peak_ready"], len(self.ready))
        if self.p.early:
            self.credits.remove(i)
            self.refill()
        self.notice()

    def notice(self, awake=False):
        if not self.ready or self.working:
            return
        if not awake and self.p.wait and len(self.ready) < self.p.batch:
            if self.armed is None:
                token = self.armed = object()
                self.m["armed"] += 1
                self.c.at(self.c.now+self.p.wait, "deadline", self.expire,
                          valid=lambda: self.armed is token)
                self.job("arm", "deferred", self.k.timer, lambda: None)
            return
        if self.armed is not None:
            self.armed = None
            self.m["canceled"] += 1
        self.enqueue(awake)

    def expire(self):
        self.armed = None
        self.m["expired"] += 1
        self.job("timer", "irq", self.k.timer, lambda: None)
        self.enqueue(False)

    def enqueue(self, awake):
        check(not self.working and self.ready, "double wakeup")
        self.working = True
        self.m["wakes"] += int(not awake)
        self.c.submit("md", "task", lambda: self.turn(awake))

    def turn(self, awake):
        # Snapshot ready results outside the lock. A continuation yields FIFO
        # without sleeping or incurring a second idle->runnable transition.
        each = self.k.scan+self.k.extra-self.k.wake+self.k.cache
        wake = 0 if awake else self.k.wake
        limit = max(1, (BUDGET-wake)//max(1, each))
        batch = [self.ready.popleft() for _ in range(min(limit, self.p.batch, len(self.ready)))]
        self.groups[len(batch)] += 1
        self.m["turns"] += 1
        self.m["peak_batch"] = max(self.m["peak_batch"], len(batch))
        duration = self.charge("wake", wake)
        duration += self.charge("scan", self.k.scan*len(batch))
        duration += self.charge("private", (self.k.extra-self.k.wake)*len(batch))
        duration += self.charge("cache", self.k.cache*len(batch))
        check(duration <= BUDGET, "turn budget")
        self.m["peak_cpu"] = max(self.m["peak_cpu"], duration)
        for i in batch:
            self.event(i, "worker")
        return Slice(duration, 0, lambda: self.retire(batch))

    def retire(self, batch):
        for i in batch:
            check(i == len(self.finish), "reordered/duplicated result")
            self.held.remove(i)
            if self.mode or not self.p.early:
                self.credits.remove(i)
            self.finish.append(self.c.now)
            self.event(i, "complete")
        self.working = False
        self.refill()
        self.notice(awake=True)

    def app(self, release):
        def start():
            self.waits.append(self.c.now-release)
            return Slice(self.s.app_cost, 0, lambda: self.responses.append(self.c.now-release))
        self.charge("app", self.s.app_cost)
        self.c.submit("app", "task", start)

    def run(self):
        c = self.c
        for i, t in enumerate(self.s.stripes):
            c.at(t, "stripe", lambda i=i: self.arrive(i))
        for t in self.s.arrivals:
            c.at(t, "app", lambda t=t: self.app(t))
        for t, cost, irq in self.s.cesa:
            c.at(t, "cesa", lambda cost=cost:
                 self.job("cesa", "task", cost, lambda: self.background.append(c.now)))
            c.at(t+PERIOD, "cesa_irq", lambda irq=irq:
                 self.job("cesa_irq", "irq", irq, lambda: self.background.append(c.now)))
        horizon = self.n*PERIOD
        c.run(horizon)
        window = dict(retired=len(self.finish), app_done=len(self.responses), app_ns=c.app,
                      app_left=len(self.s.arrivals)-len(self.responses),
                      stripe_left=self.n-len(self.finish), queued=len(self.ready))
        while c.events:
            check(not c.stopped, "event budget")
            c.run(c.events[0][0])
        check(not any((self.inbox, self.held, self.credits, self.ready, self.pending,
                       self.active, self.working, self.armed, self.irq_pending, self.tasklet, c.current,
                       c.ready, c.running_device, c.stopped)), "residue")
        check(len(self.finish) == self.n and len(self.s.arrivals) == len(self.responses)
              and len(self.background) == 2*len(self.s.cesa)
              and self.m["armed"] == self.m["expired"]+self.m["canceled"], "lost work")
        check(c.busy+c.totals["idle"] == c.now and c.busy == sum(self.all_cpu.values())
              and c.device == (0 if self.mode else sum(p.engine for p in self.paths))
              and c.app == self.s.app_cost*len(self.responses), "accounting")
        check(self.mode or self.m["callbacks"] == sum(n*g for n, g in self.groups.items()) == self.n,
              "callback/worker loss")
        return self.metrics(window)

    def metrics(self, window):
        c, m = self.c, self.m
        ends = [t+r for t, r in zip(self.s.arrivals, self.responses, strict=True)]
        end = max(self.finish[-1], max(ends+self.background, default=0))
        data = dict(**window, both_end_ns=end, work_end_ns=self.finish[-1], cpu_ns=c.busy,
                    cpu_s_GiB=round(c.busy*262144/self.n/1e9, 6),
                    maintenance_cpu=c.busy-c.app-self.all_cpu["cesa"]-self.all_cpu["cesa_irq"],
                    engine_ns=c.device, overlap_ns=c.overlap, app_p95=rank(self.responses, 95),
                    app_p99=rank(self.responses, 99), wait_p95=rank(self.waits, 95),
                    pause=max(self.waits, default=0), missed=sum(r > PERIOD for r in self.responses),
                    payload_B=m["peak_held"]*3*4096, drained=0,
                    groups=",".join(f"{n}x{g}" for n, g in sorted(self.groups.items())))
        for key in ("irqs cleanups callbacks wakes turns peak_cpu peak_q peak_ready peak_cleanup peak_batch "
                    "armed expired canceled channel_wait").split():
            data[key] = None if self.mode else m[key]
        for key in "control submit irq callback release queue arm timer wake scan private cache".split():
            data[key+"_ns"] = self.all_cpu[key]
        return data
