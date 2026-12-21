# SPDX-License-Identifier: GPL-3.0-or-later
"""Finite ordering contract for P checks, not a second timing simulator."""
from collections import Counter, deque
from contextlib import contextmanager
from dataclasses import dataclass, field
import json

from mem03.lifetime import exercise
from ram.study import check

ZERO = bytes(4096)


@dataclass
class Stripe:
    ident: int
    offset: int
    start: int
    inline: bool
    events: list = field(default_factory=list)
    refs: set = field(default_factory=set)
    residual: bytes | None = None
    ready: int | None = None
    end: int | None = None
    result: str | None = None


class Batch:
    """One FIFO channel. Hold a separate page reservation until MD retirement.

    Each method is an ordered transition. The channel lock may interrupt a
    worker between transitions. 'visible' certifies the final put AND sync.
    A token is (page slot, generation). Failed runs retain all live pages.
    """
    def __init__(self, q, batch, *, slots, wait=0, quantum=8, watchdog=64,
                 early_credit=False):
        check(all(type(x) is int for x in (q, batch, slots, wait, quantum, watchdog)),
              "integer limits")
        check(q in (1, 2) and batch in (1, 2, 4, 8), "geometry")
        check(q <= slots <= 8 and quantum > 0 and 0 <= wait < watchdog, "limits")
        self.q, self.batch, self.wait = q, batch, wait
        self.limit, self.watchdog = min(quantum, batch), watchdog
        self.early_credit = early_credit
        self.generation = [0] * slots
        self.history, self.live = {}, {}
        self.ids, self.offsets = set(), set()
        self.pending, self.completed, self.queue = deque(), deque(), deque()
        self.now, self.turn = 0, None
        self.locked = self.runnable = False
        self.failed = None
        self.counts, self.groups = Counter(), []

    def _get(self, key):
        check(self.live.get(key[0]) == key, "retired or stale token")
        return self.history[key]

    def submit(self, slot, ident, offset, *, inline=False, level=5,
               action="check", healthy=True, reshape=False, members=3):
        check(level == 5 and action == "check" and healthy and not reshape and members == 3,
              "scope")
        check(not self.locked and not self.failed, "blocked submission")
        check(type(offset) is int and offset >= 0 and offset % 4096 == 0, "stripe offset")
        check(ident not in self.ids and offset not in self.offsets, "duplicate stripe")
        check(0 <= slot < len(self.generation) and slot not in self.live, "no free slot")
        credits = len(self.live) - (len(self.queue) if self.early_credit else 0)
        check(credits < self.q, "no credit")
        self.generation[slot] += 1
        key = (slot, self.generation[slot])
        self.ids.add(ident)
        self.offsets.add(offset)
        self.live[slot] = key
        job = self.history[key] = Stripe(ident, offset, self.now, inline)
        if not inline:
            job.refs.update(("submitter", "descriptor"))
            self.pending.append(key)
        self.counts["peak_pages"] = max(self.counts["peak_pages"], len(self.live))
        self.counts["peak_dma"] = max(self.counts["peak_dma"], len(self.pending))
        return key

    def complete(self, key, residual=ZERO):
        """Device finished. A notification can be missing or coalesced."""
        job = self._get(key)
        check(self.pending and self.pending[0] == key, "not FIFO or duplicate finish")
        check(residual is None or type(residual) is bytes and len(residual) == 4096,
              "4 KiB P result required")
        self.pending.popleft()
        self.completed.append(key)
        job.residual = residual  # None represents a device error, never a mismatch.

    @contextmanager
    def cleanup(self, cause="irq"):
        check(not self.locked and cause in ("irq", "poll"), "channel lock")
        self.locked = True
        self.counts[cause] += 1
        try:
            yield
        finally:
            self.locked = False

    def callback(self, key, *, cpu_data=None):
        job = self._get(key)
        check("callback" not in job.events, "duplicate callback")
        if job.inline:
            check(not self.locked and type(cpu_data) is bytes and len(cpu_data) == 4096,
                  "inline result")
            job.residual = cpu_data
        else:
            check(self.locked and self.completed and self.completed[0] == key
                  and cpu_data is None, "cleanup order")
            self.completed.popleft()
            job.refs.remove("descriptor")
        job.events.append("callback")
        self.counts["inline" if job.inline else "callbacks"] += 1
        if job.residual is None and not self.failed:
            self._abort("dma_error", key)

    def returned(self, key):
        job = self._get(key)
        check("return" not in job.events, "duplicate return")
        if job.inline:
            check("callback" in job.events, "missing inline callback")
        else:
            job.refs.remove("submitter")
        job.events.append("return")

    def visible(self, key):
        job = self._get(key)
        check(not job.refs and {"return", "callback"} <= set(job.events),
              "mapping or issuer still live")
        check(job.ready is None and not self.failed, "duplicate or failed visibility")
        job.ready = self.now
        self.queue.append(key)
        self.counts["peak_ready"] = max(self.counts["peak_ready"], len(self.queue))
        self._notify()

    def _notify(self):
        if self.turn is not None or self.runnable or not self.queue:
            return
        if len(self.queue) < self.batch:
            if self.now - self._get(self.queue[0]).ready < self.wait:
                return
            self.counts["deadline"] += int(self.wait > 0)
        self.runnable = True
        self.counts["wake"] += 1

    def advance(self, ticks=1):
        """Logical ticks only. Oldest-ready deadline is never reset on arrival."""
        check(type(ticks) is int and ticks > 0, "clock")
        self.now += ticks
        if self.failed:
            return
        for key in self.live.values():
            if self.now - self._get(key).start >= self.watchdog:
                self._abort("timeout", key)
                return
        self._notify()

    def begin(self, *, already_active=False):
        check(not self.failed and not self.locked and self.turn is None, "worker blocked")
        check(self.runnable or already_active, "not runnable")
        self.runnable = False
        self.turn = 0

    def scan(self):
        check(not self.failed and not self.locked, "unsafe scan")
        check(self.turn is not None and self.turn < self.limit and self.queue, "no budget or work")
        key = self.queue[0]
        job = self._get(key)
        check(job.ready is not None and not job.refs and job.residual is not None,
              "not visible")
        job.events.append("worker")
        mismatch = job.residual != ZERO
        result, held, _ = exercise(job.events, inline=job.inline, mismatch=mismatch)
        check(not held and result == mismatch, "single-stripe contract")
        job.result = "mismatch" if mismatch else "clean"
        job.end = self.now
        self.queue.popleft()
        del self.live[key[0]]
        self.turn += 1
        self.counts["release"] += 1

    def park(self):
        """Atomic recheck before sleep. A full turn yields without a new wake."""
        check(not self.locked and self.turn is not None, "not draining")
        check(not self.queue or self.turn == self.limit, "stranded work")
        self.groups.append(self.turn)
        self.turn = None
        self.runnable = bool(self.queue)

    def drain(self):
        while self.runnable:
            self.begin()
            while self.queue and self.turn < self.limit:
                self.scan()
            self.park()

    def _abort(self, cause, culprit=None):
        check(not self.failed, "already stopped")
        self.failed = cause
        self.counts["discarded_ready"] = len(self.queue)
        if self.turn:
            self.groups.append(self.turn)
        self.queue.clear()
        self.runnable, self.turn = False, None
        for key in self.live.values():
            job = self._get(key)
            job.events.append("stop")
            job.result = cause if key == culprit else "stopped"
            job.end = self.now

    def stop(self):
        self._abort("stop")

    def audit(self):
        """Terminal check. No implicit recovery, even when a late callback arrives."""
        check(not self.queue and not self.runnable and self.turn is None and not self.locked,
              "unfinished worker")
        check(self.failed or not (self.pending or self.completed or self.live), "undrained")
        check(sum(self.groups) == self.counts["release"], "incomplete turn ledger")
        check(self.counts["release"] + len(self.live) == len(self.history), "release balance")
        for key, job in self.history.items():
            value, held, _ = exercise(job.events, inline=job.inline,
                                      mismatch=job.result == "mismatch")
            check(job.end is not None and job.end >= job.start, "missing duration")
            check(held == (self.live.get(key[0]) == key), "ownership")
            check((held and value is None and job.result in ("stopped", "timeout", "dma_error"))
                  or (not held and not job.refs and value is not None and
                      job.result == ("mismatch" if value else "clean")), "outcome")
        return dict(state=self.failed or "drained", held=len(self.live),
                    turns=list(self.groups), **self.counts)


def _orders(inline):
    """Two admitted checks. Preserve controller completion and cleanup FIFO."""
    def permute(left, right, order=()):
        if not left and not right:
            yield order
        if left:
            yield from permute(left[1:], right, order + ((0, left[0]),))
        if right and (any(inline) or right[0] not in "dc" or right[0] not in left):
            yield from permute(left, right[1:], order + ((1, right[0]),))

    def local(cpu):
        # d device completion, c callback, r return, v visibility publication
        return ("crv",) if cpu else ("rdcv", "drcv", "dcrv")
    for left in local(inline[0]):
        for right in local(inline[1]):
            yield from permute(left, right)


def _run(order, inline, batch, active, cut=None):
    group = Batch(2, batch, slots=2, wait=3)
    keys = [group.submit(i, 10+i, 4096*i, inline=cpu) for i, cpu in enumerate(inline)]
    if active:
        group.begin(already_active=True)
    data = (ZERO, ZERO[:-1] + b'\1')
    for pos, (i, event) in enumerate(order):
        if pos == cut:
            group.stop()
        group.advance()
        key = keys[i]
        if event == "d":
            group.complete(key, data[i])
        elif event == "c":
            if inline[i]:
                group.callback(key, cpu_data=data[i])
            else:
                with group.cleanup():
                    group.callback(key)
        elif event == "r":
            group.returned(key)
        elif not group.failed:
            group.visible(key)
        if active and not group.failed and group.queue and group.turn < group.limit:
            group.scan()
        if not active:
            group.drain()
    if cut == len(order):
        group.stop()
    if active and not group.failed:
        group.park()
    group.advance(group.wait)
    group.drain()
    result = group.audit()
    if cut is None:
        check([group.history[key].result for key in keys] == ["clean", "mismatch"],
              "cross-stripe attribution")
        check(not active or not result.get("wake"), "wake of active worker")
    return result


def audit():
    totals = Counter()
    for inline in ((False, False), (False, True), (True, False), (True, True)):
        for order in _orders(inline):
            totals["orders"] += 1
            for active in (False, True):
                for batch in (1, 2):
                    _run(order, inline, batch, active)
                    totals["drained"] += 1
                for cut in range(len(order)+1):
                    result = _run(order, inline, 2, active, cut)
                    totals["stops"] += 1
                    totals["held_pages"] += result["held"]
    return dict(totals)


if __name__ == "__main__":
    print(json.dumps(audit(), sort_keys=True))
