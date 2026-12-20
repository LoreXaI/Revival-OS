# SPDX-License-Identifier: GPL-3.0-or-later
"""Extra service demand on the QK clock, equal work under two synthetic prices.

Only lengths enter the model. The observed GET bounds pace offers, not deadlines
for the guest. The rTorrent work is deliberately placed in that same interval.
Each job has at most one outstanding unit per producer. Software first waits
for its data and then takes CPU time. In the CESA arm only, completion of
the submission task initiates DMA to the engine. One common CESA FIFO
runs asynchronously. Its direct completion IRQ is a CPU charge, not a model
of Orion routing. Neither policy changes the captured Ethernet schedule.
"""
from collections import deque
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.clock import Slice
from k6.common import require
from k6.sim06.application import geometry

SMB_BLOCK = 120 * 1024
PIECE = 64 * 1024
PRICES = dict(smb_software_ns_per_B=32, rtorrent_software_ns_per_B=12,
              submission_ns_per_B=4, engine_ns_per_B=8, irq_ns=1800)
OWNERS = ("smb", "rtorrent")


def _chunks(size, limit):
    for offset in range(0, size, limit):
        yield min(limit, size - offset)


def _smb_units(reads):
    # Approximate r5-like message volumes from each observed READ separately.
    # Both arms charge the same two walks. These are not measured S0/S1 calls.
    for size in reads:
        message = geometry(size)["message_bytes"]
        rounded = ((message + 15) // 16) * 16
        for prefix in (64, 16):
            yield from _chunks(rounded + prefix, SMB_BLOCK)


def _uint(n):
    return type(n) is int and n >= 0


def _validate(job, now):
    begin, end, size, reads, recheck, start, stop = (
        job.get(k) for k in ("begin_ns", "end_ns", "smb_B", "read_sizes_B",
                             "recheck_B", "get_start_ns", "get_end_ns"))
    require(all(map(_uint, (begin, end, size, recheck))) and now <= begin < end, "job interval")
    require(isinstance(reads, list) and all(_uint(n) and 0 < n <= 8 << 20 for n in reads)
            and sum(reads) == size, "SMB response sizes")
    if size:
        require(_uint(start) and _uint(stop) and begin <= start < stop <= end, "GET interval")
    else:
        require(start is None and stop is None and not recheck, "missing GET")


def _total(rows):
    keys = ("input_B", "work_B", "memory_B", "units", "completed", "completed_B",
            "task_ns", "task_wait_ns", "irq_ns", "irq_wait_ns", "irq_count",
            "transfer_ns", "engine_ns", "queue_wait_ns")
    total = {k: sum(row[k] for row in rows) for k in keys}
    total["cpu_ns"] = total["task_ns"] + total["irq_ns"]
    total["pending"] = total["units"] - total["completed"]
    return total


class _Load:
    def __init__(self, clock, mode, transfer):
        self.clock, self.mode, self.transfer = clock, mode, transfer
        self.jobs = {}
        self.engine_free = clock.now
        self.engine_queue = deque()

    def _cpu(self, owner, row, kind, duration, done):
        ready = self.clock.now

        def finish():
            row[kind + "_ns"] += duration
            row[kind + "_wait_ns"] += self.clock.now - ready - duration
            if kind == "irq":
                row["irq_count"] += 1
            done()

        self.clock.submit(owner + "." + kind, kind,
                          lambda: Slice(duration, duration if kind == "irq" else 0, finish))

    def _enqueue(self, owner, row, size, done):
        # One serialized path. No speculative next fetch during computation.
        self.engine_queue.append((self.clock.now, owner, row, size, done))
        if len(self.engine_queue) == 1:
            self._fetch()

    def _fetch(self):
        queued, owner, row, size, done = self.engine_queue[0]
        row["queue_wait_ns"] += self.clock.now - queued
        elapsed = size * PRICES["engine_ns_per_B"]

        def compute():
            self.engine_free = self.clock.now + elapsed
            self.clock.at(self.engine_free, owner + ".completion", complete, resource="cesa")

        def complete():
            row["engine_ns"] += elapsed
            self._cpu(owner, row, "irq", PRICES["irq_ns"], done)
            self.engine_queue.popleft()
            if self.engine_queue:
                self._fetch()

        self._memory(owner, row, size, compute)

    def _memory(self, owner, row, size, done):
        submitted = self.clock.now
        called = False

        def fetched():
            nonlocal called
            require(not called, "duplicate memory callback")
            called = True
            row["transfer_ns"] += self.clock.now - submitted
            done()

        row["memory_B"] += size
        self.transfer(owner, size, fetched)

    def _schedule(self, job, owner, payload, chunks):
        units = list(chunks) if self.mode != "none" else []
        row = _total([])
        row.update(input_B=payload, work_B=sum(units), units=len(units),
                   finish_ns=None, spill_ns=0)
        self.jobs[job["id"]][owner] = row
        if not units:
            return
        start, end = job["get_start_ns"], job["get_end_ns"]

        def offer():
            size = units[row["completed"]]

            def done():
                row["completed"] += 1
                row["completed_B"] += size
                if row["completed"] == len(units):
                    row.update(finish_ns=self.clock.now, spill_ns=max(0, self.clock.now - end))
                else:
                    due = start + (end - start) * row["completed_B"] // row["work_B"]
                    self.clock.at(max(due, self.clock.now), owner + ".offer", offer)

            if self.mode == "software":
                cpu = size * PRICES[owner + "_software_ns_per_B"]
                self._memory(owner, row, size, lambda: self._cpu(owner, row, "task", cpu, done))
            else:
                def submit_dma():
                    self._enqueue(owner, row, size, done)
                self._cpu(owner, row, "task", size * PRICES["submission_ns_per_B"], submit_dma)

        self.clock.at(start, owner + ".offer", offer)

    def summary(self):
        rows = {name: {owner: {**row, **_total([row])} for owner, row in job.items()}
                for name, job in self.jobs.items()}
        totals = {owner: _total([j[owner] for j in rows.values()]) for owner in OWNERS}
        total = _total(list(totals.values()))
        complete = total["pending"] == 0
        if complete:
            for owner, account in totals.items():
                work = account["work_B"]
                interrupts = account["units"] if self.mode == "cesa" else 0
                price = "submission_ns_per_B" if self.mode == "cesa" else owner + "_software_ns_per_B"
                require(work == account["memory_B"] == account["completed_B"], "producer bytes")
                require(account["irq_count"] == interrupts and
                        account["irq_ns"] == interrupts * PRICES["irq_ns"] and
                        account["task_ns"] == work * PRICES[price], "producer CPU")
                require(account["engine_ns"] == (work * PRICES["engine_ns_per_B"] if interrupts else 0),
                        "producer engine charge")
        return dict(total, **totals, jobs=rows, mode=self.mode, complete=complete,
                    prices=dict(PRICES), source_kind="simulated", fit_allowed=False,
                    cost_origin="synthetic_unfitted", feedback=False,
                    demand="two_smb_walks_per_read_and_one_per_piece_in_get_interval")


def install(clock, jobs, mode, transfer):
    """Schedule on an existing clock. Call summary() after draining it."""
    require(isinstance(jobs, list) and mode in ("none", "software", "cesa") and callable(transfer),
            "producer configuration")
    seen = set()
    for job in jobs:
        require(isinstance(job, dict), "producer job")
        key = job.get("id")
        require(isinstance(key, str) and key and key not in seen, "job identity")
        seen.add(key)
        _validate(job, clock.now)
    load = _Load(clock, mode, transfer)
    for job in jobs:
        load.jobs[job["id"]] = {}
        load._schedule(job, "smb", job["smb_B"], _smb_units(job["read_sizes_B"]))
        load._schedule(job, "rtorrent", job["recheck_B"], _chunks(job["recheck_B"], PIECE))
    return load
