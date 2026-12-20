# SPDX-License-Identifier: GPL-3.0-or-later
"""One synthetic DMA bus, independent of CPU dispatch and IRQ accounting.

FIFO unless a quantum is specified. A partial request returns to the tail,
giving each other waiting request one turn before its next grant. This is
fairness between requests, not device weights or a DRAM controller model.
"""
from collections import deque
from dataclasses import dataclass
from typing import Callable


@dataclass
class _Request:
    owner: str
    size: int
    done: Callable
    arrival: int
    owner_busy_at_arrival: int
    sent: int = 0
    charged: int = 0


def _positive(value):
    return type(value) is int and value > 0


def _check(ok, reason):
    if not ok:
        raise RuntimeError("DMA bus: " + reason)


class Memory:
    def __init__(self, clock, bandwidth, quantum_B=None):
        """bandwidth in MiB/s. None is a synchronous no-delay control."""
        if bandwidth is not None and not _positive(bandwidth):
            raise ValueError("invalid bandwidth")
        if quantum_B is not None and not _positive(quantum_B):
            raise ValueError("invalid quantum")
        self.clock, self.bandwidth, self.quantum = clock, bandwidth, quantum_B
        self.queue = deque()
        self.active = None
        self.accounts = {}
        self.peak = 0
        self.last = clock.now
        self.integral = 0
        self.occupied = 0

    def _account(self):
        # Integrate the waiting population between changes of membership.
        now = self.clock.now
        dt = now - self.last
        _check(dt >= 0, "time regression")
        self.integral += len(self.queue) * dt
        if self.active is not None:
            self.occupied += dt
            self.accounts[self.active.owner]["busy_ns"] += dt
        self.last = now

    def transfer(self, owner, size_B, done):
        """Enqueue one byte demand. Complete once, without submitting CPU work."""
        if not isinstance(owner, str) or not owner.strip() or not _positive(size_B) or not callable(done):
            raise ValueError("invalid DMA request")
        self._account()
        if owner not in self.accounts:
            self.accounts[owner] = dict(requests=0, completed=0, bytes=0, transferred_B=0,
                                        turns=0, busy_ns=0, wait_ns=0, cross_wait_ns=0,
                                        max_wait_ns=0, max_latency_ns=0, latency_ns=0, peak_pending=0)
        a = self.accounts[owner]
        a["requests"] += 1
        a["bytes"] += size_B
        a["peak_pending"] = max(a["peak_pending"], a["requests"] - a["completed"])
        self.peak = max(self.peak, len(self.queue) + int(self.active is not None) + 1)
        if self.bandwidth is None:
            a["transferred_B"] += size_B
            a["completed"] += 1
            done()
            return
        self.queue.append(_Request(owner, size_B, done, self.clock.now, a["busy_ns"]))
        if self.active is None:
            self._grant()

    def _grant(self):
        req = self.active = self.queue.popleft()
        count = min(req.size - req.sent, self.quantum or req.size)
        rate = self.bandwidth * (1 << 20)
        # Round the cumulative demand of THIS request, not each turn.
        target = ((req.sent + count) * 1_000_000_000 + rate - 1) // rate
        self.clock.at(self.clock.now + target - req.charged, "dma.turn",
                      lambda: self._finish(count, target), resource="memory")

    def _finish(self, count, target):
        self._account()
        req, self.active = self.active, None
        a = self.accounts[req.owner]
        req.sent += count
        req.charged = target
        a["turns"] += 1
        a["transferred_B"] += count
        if req.sent < req.size:
            self.queue.append(req)
        else:
            latency = self.clock.now - req.arrival
            wait = latency - req.charged
            # A work-conserving bus spends the whole interval serving this
            # owner or another. Same-owner backlog is excluded from cross.
            cross = latency - (a["busy_ns"] - req.owner_busy_at_arrival)
            _check(0 <= cross <= wait, "contention attribution")
            a["completed"] += 1
            a["wait_ns"] += wait
            a["cross_wait_ns"] += cross
            a["latency_ns"] += latency
            a["max_wait_ns"] = max(a["max_wait_ns"], wait)
            a["max_latency_ns"] = max(a["max_latency_ns"], latency)
        if self.queue:
            self._grant()
        if req.sent == req.size:
            req.done()

    def summary(self):
        """Drained bus only. Aggregate waits can exceed elapsed time."""
        _check(self.active is None and not self.queue, "undrained requests")
        rows = list(self.accounts.values())
        for a in rows:
            _check(a["requests"] == a["completed"] and a["bytes"] == a["transferred_B"],
                   "request or byte imbalance")
            _check(a["latency_ns"] == a["busy_ns"] + a["wait_ns"], "service imbalance")
        totals = {k: sum(a[k] for a in rows) for k in (
            "requests", "completed", "bytes", "transferred_B", "turns", "busy_ns",
            "wait_ns", "cross_wait_ns", "latency_ns")}
        _check(totals["wait_ns"] == self.integral and totals["busy_ns"] == self.occupied,
               "queue or occupancy integral")
        return dict(bandwidth_MiB_s=self.bandwidth, quantum_B=self.quantum,
                    peak_pending=self.peak, queue_integral_ns=self.integral,
                    max_wait_ns=max((a["max_wait_ns"] for a in rows), default=0),
                    max_latency_ns=max((a["max_latency_ns"] for a in rows), default=0),
                    by_owner={name: row.copy() for name, row in self.accounts.items()}, **totals)
