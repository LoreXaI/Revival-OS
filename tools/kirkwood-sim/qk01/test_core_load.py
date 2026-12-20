# SPDX-License-Identifier: GPL-3.0-or-later
"""Producer accounting on the same core and DMA bus as the network replay."""
import json
import unittest

if __package__:
    from .core_load import install, PRICES, SMB_BLOCK, PIECE
    from .core_memory import Memory
else:
    from core_load import install, PRICES, SMB_BLOCK, PIECE
    from core_memory import Memory
from core.clock import Clock, Slice


def job(*sizes, pieces=0):
    return dict(id="case", begin_ns=0, end_ns=5000, smb_B=sum(sizes),
                read_sizes_B=list(sizes), get_start_ns=100 if sizes else None,
                get_end_ns=4000 if sizes else None, recheck_B=pieces)


def execute(data, mode, bandwidth=1024):
    clock = Clock()
    memory = Memory(clock, bandwidth, 4096)
    load = install(clock, [data], mode, memory.transfer)
    clock.run(3_000_000_000)
    assert not clock.stopped
    return load.summary(), memory.summary(), clock


class Producers(unittest.TestCase):
    def test_equal_footprint_with_shared_engine_and_residual(self):
        data = job(8 << 20, 16, pieces=384 * PIECE + 16)
        expected = 2 * sum(n+80 for n in data["read_sizes_B"]) + 2 * (64+16)
        for mode in ("cesa", "software"):
            result, ram, clock = execute(data, mode)
            self.assertTrue(result["complete"])
            self.assertFalse(result["feedback"] or result["fit_allowed"])
            self.assertEqual(result["smb"]["units"], 69+69+2)
            self.assertEqual(result["smb"]["work_B"], expected)
            self.assertEqual(result["rtorrent"]["units"], 385)
            self.assertEqual(result["rtorrent"]["work_B"], data["recheck_B"])
            self.assertEqual(result["memory_B"], ram["transferred_B"])
            self.assertEqual(result["transfer_ns"], ram["latency_ns"])
            self.assertEqual(result["completed"], ram["completed"])
            self.assertEqual(result["task_ns"], clock.totals["task"])
            self.assertEqual(result["irq_ns"], clock.totals["irq"])
            self.assertEqual(result["cpu_ns"], clock.now-clock.totals["idle"])
            self.assertEqual(json.loads(json.dumps(result)), result)
            if mode == "cesa":
                self.assertEqual(result["irq_count"], 525)
                self.assertEqual(result["engine_ns"], result["work_B"] * PRICES["engine_ns_per_B"])
                self.assertGreater(result["queue_wait_ns"], 0)
                self.assertGreater(result["jobs"]["case"]["rtorrent"]["spill_ns"], 0)
            else:
                self.assertEqual(result["irq_count"] + result["engine_ns"] + result["queue_wait_ns"], 0)

    def test_order_of_software_wait_and_autonomous_dma(self):
        for mode in ("cesa", "software"):
            clock = Clock()
            fetches = []

            def transfer(owner, size, done):
                fetches.append((clock.now, size))
                clock.at(clock.now + 300, "fetch", done)

            load = install(clock, [job(16)], mode, transfer)
            clock.at(100, "mac", lambda: clock.submit(
                "mac", "irq", lambda: Slice(200, 200, lambda: None)))
            clock.run(100_000)
            self.assertEqual(load.summary()["transfer_ns"], 600)
            task = clock.jobs[1]
            self.assertEqual(task[0], "smb.task")
            if mode == "cesa":
                self.assertEqual(fetches[0], (task[2], 160))
                self.assertEqual(task[2], 100 + 200 + 160 * PRICES["submission_ns_per_B"])
                self.assertEqual(clock.jobs[2][:2], (
                    "smb.irq", task[2] + 300 + 160 * PRICES["engine_ns_per_B"]))
            else:
                self.assertEqual(fetches[0], (100, 160))
                self.assertEqual(task[1], 100 + 300)
                self.assertEqual(load.engine_free, 0)
                self.assertEqual(load.summary()["irq_count"], 0)

    def test_responses_do_not_merge(self):
        single, _, _ = execute(job(SMB_BLOCK), "software")
        split, _, _ = execute(job(SMB_BLOCK-16, 16), "software")
        self.assertEqual(single["input_B"], split["input_B"])
        self.assertEqual(split["memory_B"]-single["memory_B"], 2 * 80 + 64 + 16)
        odd, _, _ = execute(job(1), "cesa")
        self.assertEqual(odd["memory_B"], 2 * 96 + 64 + 16)

    def test_preemption_is_not_double_charged(self):
        clock = Clock()
        bus = Memory(clock, None)
        load = install(clock, [job(600)], "software", bus.transfer)
        clock.at(110, "external", lambda: clock.submit(
            "mac", "irq", lambda: Slice(1500, 1500, lambda: None)))
        clock.run(1_000_000)
        row = load.summary()
        self.assertEqual(row["task_wait_ns"], 1500)
        self.assertEqual(row["cpu_ns"] + 1500, clock.now-clock.totals["idle"])
        self.assertEqual(row["irq_ns"], 0)

    def test_neutral_controls(self):
        for data, mode in ((job(), "cesa"), (job(1000), "none")):
            row, bus, _ = execute(data, mode)
            self.assertEqual(row["cpu_ns"] + row["units"] + bus["requests"], 0)

    def test_missing_and_duplicate_memory_callback(self):
        clock = Clock()
        waiters = []
        p = install(clock, [job(16)], "cesa", lambda who, size, done: waiters.append(done))
        clock.run(1000)
        self.assertFalse(p.summary()["complete"])
        self.assertEqual(p.summary()["pending"], 2)
        waiters[0]()
        with self.assertRaises(ValueError):
            waiters[0]()

    def test_reject_bad_inputs_before_scheduling(self):
        clock = Clock()
        bus = Memory(clock, None)
        for bad in [dict(job(16), get_end_ns=5001), dict(job(16), smb_B=32),
                    job(pieces=10), job(True), job(0), job(-1), dict(job(10), begin_ns=-1)]:
            with self.assertRaises(ValueError):
                install(clock, [job(10), dict(bad, id="bad")], "software", bus.transfer)
        with self.assertRaises(ValueError):
            install(clock, [job(10), job(20)], "cesa", bus.transfer)
        self.assertFalse(clock.events)


if __name__ == "__main__":
    unittest.main()
