# SPDX-License-Identifier: GPL-3.0-or-later
"""Exact integrals on the existing SIM-05 event boundaries."""
from collections import Counter, deque
from heapq import heappop

if __package__:
    from . import bridge
else:
    import bridge
from core.timed import PhaseClock
from k6.common import require


class Timeline(PhaseClock):
    """Report CPU, autonomous work and queueing without adding their clocks."""

    def __init__(self, **kw):
        super().__init__(**kw)
        self.jobs = deque(maxlen=0)
        self.storage = self.memory = self.load = None
        self.pending_detail = dict
        self.observe = None
        self.wall = Counter()
        self.waits = Counter()
        self.cpu_wait_integral = 0
        self.preempted = {}
        self.overlap_by_owner = Counter()

    def _charge(self, t):
        dt = t - self.now
        if dt:
            a = self.memory.active if self.memory else None
            if self.observe is not None:
                self.observe(self, t)
            # A software memory demand delays its consumer. It is not DMA.
            software = a and a.owner in ("smb", "rtorrent") and self.load.mode == "software"
            dma = bool(a and not software)
            engine = bool(self.load and self.now < self.load.engine_free)
            ports = self.storage.media_active if self.storage else 0
            busy = bool(self.current)
            w = self.wall
            w["cpu_busy_ns" if busy else "cpu_idle_ns"] += dt
            w["autonomous_ns" if dma or engine or ports else "no_device_ns"] += dt
            if busy and (dma or engine or ports):
                w["cpu_device_overlap_ns"] += dt
            if dma:
                w["dma_ns"] += dt
                if busy:
                    w["cpu_dma_overlap_ns"] += dt
                    self.overlap_by_owner[a.owner] += dt
                if engine:
                    require(a.owner not in ("smb", "rtorrent"), "same-engine overlap")
                    w["engine_dma_overlap_ns"] += dt
            if dma and not busy:
                w["idle_dma_ns"] += dt
            if software:
                w["software_memory_ns"] += dt
            if engine:
                w["engine_ns"] += dt
            if ports:
                w["media_ns"] += dt
                w["media_port_sum_ns"] += dt * ports
            self.cpu_wait_integral += len(self.ready) * dt
        super()._charge(t)

    def _dispatch(self):
        old = self.current
        super()._dispatch()
        new = self.current
        if old is new:
            return
        if old:
            self.preempted[old.order] = self.now
        if new.name == "sentinel":
            return
        if new.order in self.preempted:
            self.waits["preemptions"] += 1
            self.waits["preempted_ns"] += self.now - self.preempted.pop(new.order)
        else:
            self.waits["first_dispatch_ns"] += self.now - new.ready

    def snapshot_times(self):
        keys = ("cpu_busy", "cpu_idle", "autonomous", "cpu_device_overlap",
                "dma", "cpu_dma_overlap", "idle_dma", "engine", "engine_dma_overlap",
                "software_memory", "media", "media_port_sum")
        result = {k + "_ns": self.wall[k + "_ns"] for k in keys}
        result.update(elapsed_ns=self.now, irq_off_ns=self.blocked,
                      cpu_by_context_ns=dict(self.totals),
                      cpu_dma_by_owner_ns=dict(self.overlap_by_owner))
        overlap = result["cpu_device_overlap_ns"]
        result["cpu_only_ns"] = result["cpu_busy_ns"] - overlap
        result["device_only_ns"] = result["autonomous_ns"] - overlap
        result["neither_ns"] = result["cpu_idle_ns"] - result["device_only_ns"]
        # The four disjoint bins cover the interval, even with multiple ports.
        require(result["cpu_dma_overlap_ns"] + result["idle_dma_ns"] == result["dma_ns"]
                and sum(self.overlap_by_owner.values()) == result["cpu_dma_overlap_ns"],
                "DMA overlap")
        bins = [result[k+"_ns"] for k in ("cpu_only", "device_only", "neither", "cpu_device_overlap")]
        require(min(bins) >= 0 and sum(bins) == self.now and
                self.wall["no_device_ns"] + result["autonomous_ns"] == self.now and
                result["cpu_idle_ns"] == self.totals["idle"], "wall clock imbalance")
        return result

    def run(self, horizon):
        limit = max(2_000_000, 160 * len(self.events))
        super().run(horizon, limit=limit)
        self.observed = self.snapshot_times()
        self.pending_at_end = dict(cpu=len(self.ready) + int(bool(self.current)),
                                   memory=len(self.memory.queue) + int(bool(self.memory.active)),
                                   member=sum(map(len, self.storage.queues)),
                                   **self.pending_detail())
        steps = 0
        while self.events and not self.stopped:
            t, *_, valid = self.events[0]
            # Do not charge a tail for a cancelled future timer.
            if valid is not None and not valid():
                heappop(self.events)
                continue
            steps += 1
            require(steps <= limit and t <= horizon + 120_000_000_000, "drain guard")
            super().run(t, limit=limit)
        require(not self.stopped and not self.current and not self.ready and not self.preempted,
                "CPU drain failed")
