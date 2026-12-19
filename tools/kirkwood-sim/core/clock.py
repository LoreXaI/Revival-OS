"""One integer event calendar and one resumable, fixed-priority processor."""
from collections import Counter
from dataclasses import dataclass
from heapq import heappop, heappush
from itertools import count

LEVEL = {"irq": 0, "napi": 1, "deferred": 2, "task": 3}


@dataclass
class Slice:
    duration: int
    blocked: int
    finish: object


@dataclass
class Job:
    name: str
    context: str
    origin: int
    ready: int
    order: int
    prepare: object
    plan: Slice = None
    used: int = 0


class Clock:
    def __init__(self, *, trace=False, cpu_first=False):
        self.now = self.parent = self.generation = 0
        self.serial = count(1)
        self.events, self.ready = [], []
        self.current = None
        self.totals = Counter()
        self.blocked = 0
        self.trace = [] if trace else None
        self.cpu_priority = 0 if cpu_first else 70
        self.snapshot = lambda: {}
        self.stopped = None
        self.dispatch_queued = False
        self.jobs = []

    def at(self, t, name, fn, *, priority=10, resource="hardware", parent=None, valid=None):
        if type(t) is not int or t < self.now:
            raise ValueError("non-monotone integer clock")
        serial = next(self.serial)
        heappush(self.events, (t, priority, serial, self.parent if parent is None else parent,
                              resource, name, fn, valid))
        return serial

    def _request_dispatch(self):
        if not self.dispatch_queued:
            self.dispatch_queued = True
            self.at(self.now, "dispatch", self._dispatch, priority=100, resource="cpu")

    def submit(self, name, context, prepare):
        job = Job(name, context, self.parent, self.now, next(self.serial), prepare)
        self._queue(job)
        self._request_dispatch()
        return job

    def _queue(self, job):
        heappush(self.ready, (LEVEL[job.context], job.order, job))

    def _off(self):
        job = self.current
        return bool(job and job.used < job.plan.blocked)

    def _charge(self, t):
        dt = t - self.now
        j = self.current
        if j:
            if j.used + dt > j.plan.duration:
                raise RuntimeError("CPU overrun")
            self.blocked += min(dt, max(0, j.plan.blocked - j.used))
            j.used += dt
            self.totals[j.context] += dt
        else:
            self.totals["idle"] += dt
        self.now = t

    def _dispatch(self):
        self.dispatch_queued = False
        if not self.ready:
            return
        rank, _, nxt = self.ready[0]
        old = self.current
        if old:
            if self._off() or LEVEL[old.context] <= rank:
                self.reason = "irq-off" if self._off() else "priority"
                self.detail = {"waiting": nxt.name}
                return
            self._queue(old)
        heappop(self.ready)
        self.current = nxt
        self.generation += 1
        gen = self.generation
        fresh = nxt.plan is None
        self.reason = "preempt" if old else ("start" if fresh else "resume")
        if fresh:
            nxt.plan = nxt.prepare()
            plan = nxt.plan
            if (type(plan.duration) is not int or type(plan.blocked) is not int or
                    not 0 <= plan.blocked <= plan.duration or
                    (nxt.context == "irq" and plan.blocked != plan.duration)):
                raise ValueError("invalid CPU slice")
        self.detail.update(job=nxt.name, ready_event=nxt.origin, wait_ns=self.now-nxt.ready-nxt.used,
                           remaining_ns=nxt.plan.duration-nxt.used)
        if old:
            self.detail["paused"] = old.name
        boundary = nxt.plan.blocked if self._off() else nxt.plan.duration
        self.at(self.now + boundary - nxt.used, "boundary", self._boundary,
                priority=self.cpu_priority, resource=nxt.context, valid=lambda: self.generation == gen)

    def _boundary(self):
        j = self.current
        if j.used < j.plan.duration:
            # End of a critical prefix. A pending IRQ can now preempt the tail.
            self.reason = "irq-enable"
            gen = self.generation
            self.at(self.now + j.plan.duration - j.used, "boundary", self._boundary,
                    priority=self.cpu_priority, resource=j.context, valid=lambda: self.generation == gen)
        else:
            self.current = None
            self.reason = "finish"
            self.detail = dict(job=j.name, execution_ns=j.used, wait_ns=self.now-j.ready-j.used)
            self.jobs.append((j.name, j.ready, self.now, j.used))
            j.plan.finish()
        self._request_dispatch()

    def state(self):
        return dict(cpu=self.current.name if self.current else "idle", irq_off=self._off(),
                    ready=[j.name for _, _, j in sorted(self.ready)], **self.snapshot())

    def run(self, horizon, limit=200000):
        if type(horizon) is not int or horizon < self.now:
            raise ValueError("invalid horizon")
        processed = 0
        while self.events and not self.stopped and self.events[0][0] <= horizon:
            t, pri, eid, parent, resource, action, fn, valid = heappop(self.events)
            if valid is not None and not valid():
                continue
            if processed >= limit:
                self.stopped = "event_limit"
                break
            processed += 1
            self._charge(t)
            self.parent = eid
            self.reason, self.detail = "", {}
            if self.trace is not None:
                before = self.state()
            fn()
            if self.trace is not None:
                self.trace.append(dict(event_id=eid, parent=parent, time_ns=t, priority=pri,
                                       sequence=eid, resource=resource, action=action,
                                       reason=self.reason, detail=self.detail,
                                       before=before, after=self.state()))
        if not self.stopped:
            self._charge(horizon)
        if sum(self.totals.values()) != self.now or self.blocked > self.now-self.totals["idle"]:
            raise RuntimeError("CPU time not conserved")
