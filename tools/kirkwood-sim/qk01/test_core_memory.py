# SPDX-License-Identifier: GPL-3.0-or-later
"""DMA contention experiments and accounting checks."""
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.clock import Clock, Slice
if __package__:
    from .core_memory import Memory
else:
    from core_memory import Memory


class Bus(unittest.TestCase):
    def test_fifo_vs_turns(self):
        def run(quantum):
            clock = Clock()
            memory = Memory(clock, 125, quantum_B=quantum)
            ends = {}
            for owner, n in (("disk", 1 << 20), ("rx", 4096), ("tx", 4096)):
                memory.transfer(owner, n, lambda key=owner: ends.update({key: clock.now}))
            clock.run(10_000_000)
            self.assertEqual(clock.totals["idle"], clock.now)
            result = memory.summary()
            self.assertEqual(result["queue_integral_ns"], result["wait_ns"])
            self.assertEqual(result["wait_ns"], result["cross_wait_ns"])
            self.assertEqual(result["peak_pending"], 3)
            return ends, result

        a, whole = run(None)
        b, turns = run(4096)
        self.assertEqual(a, dict(disk=8_000_000, rx=8_031_250, tx=8_062_500))
        self.assertEqual(b, dict(rx=62_500, tx=93_750, disk=8_062_500))
        self.assertEqual(whole["busy_ns"], turns["busy_ns"])
        self.assertEqual(whole["turns"], 3)
        self.assertEqual(turns["turns"], 258)
        self.assertEqual(turns["wait_ns"], 156_250)

    def test_partial_turn_and_same_owner(self):
        clock = Clock()
        bus = Memory(clock, 125)
        def submit(owner):
            bus.transfer(owner, 4096, lambda: None)
        submit("eth")
        clock.at(1000, "submit", lambda: submit("eth"))
        clock.at(2000, "submit", lambda: submit("md"))
        clock.run(93_750)
        totals = bus.summary()
        self.assertEqual(totals["by_owner"]["eth"]["cross_wait_ns"], 0)
        self.assertEqual(totals["by_owner"]["eth"]["wait_ns"], 30_250)
        self.assertEqual(totals["cross_wait_ns"], 60_500)
        self.assertEqual(totals["wait_ns"], 90_750)

    def test_reentrant_and_cpu_independent(self):
        clock = Clock()
        bus = Memory(clock, 125, 4096)
        out = []
        def first():
            out.append(clock.now)
            bus.transfer("rx", 4096, lambda: out.append(clock.now))
        bus.transfer("rx", 4096, first)
        bus.transfer("tx", 4096, lambda: out.append(-clock.now))
        clock.submit("worker", "task", lambda: Slice(150_000, 0, lambda: None))
        clock.run(150_000)
        self.assertEqual(out, [31_250, -62_500, 93_750])
        self.assertEqual(clock.totals["task"], 150_000)
        self.assertEqual(bus.summary()["busy_ns"], 93_750)

    def test_disabled(self):
        clock = Clock()
        bus = Memory(clock, None)
        seen = []
        bus.transfer("tx", 10, lambda: seen.append(clock.now))
        self.assertEqual(seen, [0])
        self.assertFalse(clock.events)
        result = json.loads(json.dumps(bus.summary()))
        self.assertEqual(result["busy_ns"], 0)
        self.assertEqual(result["completed"], 1)
        self.assertEqual(result["transferred_B"], 10)

    def test_rounding_tail_and_incomplete(self):
        for quantum in (None, 4096, 3):
            clock = Clock()
            bus = Memory(clock, 500, quantum)
            self.assertEqual(bus.summary()["requests"], 0)
            bus.transfer("eth", 4097, lambda: None)
            clock.run(7800)
            with self.assertRaises(RuntimeError):
                bus.summary()
            clock.run(8000)
            self.assertEqual(bus.summary()["busy_ns"], 7815)

    def test_invalid(self):
        clock = Clock()
        bus = Memory(clock, 125)
        for bad in (False, 1.5, 0, -1):
            with self.assertRaises(ValueError):
                Memory(clock, bad)
            with self.assertRaises(ValueError):
                Memory(clock, 125, bad)
            with self.assertRaises(ValueError):
                bus.transfer("tx", bad, lambda: None)
        for owner, done in (("", lambda: None), (1, lambda: None), ("rx", None)):
            with self.assertRaises(ValueError):
                bus.transfer(owner, 10, done)
        self.assertEqual(bus.summary()["requests"], 0)
