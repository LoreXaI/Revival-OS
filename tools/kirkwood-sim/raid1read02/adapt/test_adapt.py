# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent static controls and temporal invariants, no device access."""
from dataclasses import replace
from unittest import TestCase

from raid1read.mech.model import M, MS, run

from .control import Bounds, FIXED, Control, STEP
from .model import Scenario, Replay
from .suite import CUT, RELEASE, objections


class Adapt(TestCase):
    def test_equivalence_01(self):
        for name, window in FIXED.items():
            with self.subTest(name=name):
                lines = []
                model = Replay(name, Scenario(), lines)
                a = model.run()
                trace = []
                policy = "region" if name.startswith("COOP") else "single"
                b = run(replace(model.c, policy=policy, window=window), trace)
                # Compare not only totals but order, addresses, media, IRQ and consumption.
                self.assertEqual([io for io, _, _ in lines], trace)
                self.assertEqual(a["joint_ns"] * MS // b["end_ns"], b["overlap_ppm"])
                self.assertEqual(a["peak_KiB"], b["ahead_KiB"])
                self.assertEqual(a["pending_KiB"], b["pending_KiB"])
                for key in ("end_ns", "cpu_ns", "first_us", "sectors", "commands", "stall_ns"):
                    self.assertEqual(a[key], b[key])

    def test_domain(self):
        for cfg in (Scenario(instructions=((255, 512, 512, 1, 0),)),
                    Scenario(instructions=((0, 512, 512, 1, 0), (0, 512, 512, 1, 1))),
                    Scenario(budget=128), Scenario(seek_at=1), Scenario(demand=0)):
            with self.assertRaises(ValueError):
                Replay("REF", cfg)
        for args in ((128, 512, 0, 2), (1.0, 512, 0, 1), (64, 512, 1, 1)):
            with self.assertRaises(ValueError):
                Bounds(*args)
        with self.assertRaises(ValueError):
            Control("unknown", 16*M)

    def test_no_future_information(self):
        cfg = Scenario(size=40*M)
        t1, t2 = [], []
        a = Replay("HYBRID", cfg, t1).run()
        b = Replay("HYBRID", replace(cfg, stop=20*M), t2).run()
        self.assertEqual([(i.issue, i.lba) for i, _, _ in t1[:len(t2)]],
                         [(i.issue, i.lba) for i, _, _ in t2])
        self.assertEqual(a["waste_KiB"], 0)
        self.assertEqual(sum(i.length for i, _, _ in t2 if not i.consume), b["waste_KiB"])
        self.assertEqual(b["waste_KiB"], 8*M - STEP)
        self.assertEqual(max(i.done for i, _, _ in t2), b["end_ns"] + b["drain_ns"])

    def test_reset_and_stale(self):
        trace = []
        replay = Replay("HYBRID", Scenario(size=70*M, seek_at=40*M), trace)
        a = replay.run()
        reader = replay.readers[0]
        self.assertEqual(a["waste_KiB"], sum(i.length for i, _, _ in trace if not i.consume))
        self.assertGreater(a["waste_KiB"], 0)
        self.assertTrue(all(i.lba >= 2048*M for i, _, _ in trace if i.offset >= 40*M and i.consume))
        self.assertIn([40*M, STEP, 0], [l[1:] for l in reader.levels])
        self.assertEqual([i.offset for i, _, _ in trace if i.consume], list(range(0, 70*M, STEP)))

    def test_pressure_not_revocation(self):
        trace = []
        small = Scenario(size=160*M, instructions=(CUT, RELEASE))
        trial = Replay("HYBRID", small, trace)
        a = trial.run()
        t, held, target, delay, ready, last = a["transitions"][0]
        self.assertEqual((held, target), (8*M, STEP))
        self.assertGreater(held, ready)
        self.assertTrue(0 < last < delay < 250*MS)
        self.assertEqual(last, max(i.done for i, _, dual in trace if dual and i.issue < t) - t)
        self.assertTrue(all(not dual for i, _, dual in trace if t <= i.issue < 1250*MS))
        self.assertFalse(any(t <= i.issue < t + delay for i, _, _ in trace))
        slow = Scenario(size=24*M, reader=13, instructions=(CUT, (750, *RELEASE[1:])))
        self.assertIsNone(Replay("COOP8", slow).run()["transitions"][0][3])

    def test_feedback_and_continuity(self):
        cfg = Scenario(size=96*M)
        a = Replay("HYBRID", cfg).run()
        b = Replay("NO_PROBE", cfg).run()
        self.assertEqual(b["dual_commands"], 0)
        self.assertGreater(a["MiB_s"], b["MiB_s"])
        burst = replace(cfg, pause_ms=50)
        self.assertLess(Replay("HYBRID", burst).run()["reversals"],
                        Replay("NO_HYST", burst).run()["reversals"])
        stalled = replace(cfg, outage_ms=250)
        veto = objections(Replay("HYBRID", stalled).run(), Replay("GLOBAL512", stalled).run())
        self.assertIn("max_us", veto)

    def test_shared_pool_and_probes(self):
        cfg = Scenario(size=96*M, second=32*M, budget=4*M, probe=True)
        for policy in ("COOP8", "PIN", "HYBRID"):
            a = Replay(policy, cfg).run()
            self.assertLessEqual(a["peak_KiB"], 4*M)
            self.assertEqual(sum(a["sectors"]), 2*(cfg.size + cfg.second))
            self.assertGreater(a["probe_max_ns"], 0)
            self.assertGreater(a["second_duration_ns"], 0)

    def test_affinity_with_and_without_permission(self):
        for name in ("PIN", "PIN512"):
            trace = []
            cfg = Scenario(size=128*M, second=32*M, instructions=((750, 8*M, 8*M, 0, 0),))
            trial = Replay(name, cfg, trace)
            trial.run()
            secondary = [(i, dual) for i, index, dual in trace if index == 1]
            self.assertEqual({i.disk for i, _ in secondary}, {0, 1})
            for io, dual in secondary:
                self.assertEqual(io.disk, int(io.issue < 750*MS))
                self.assertEqual(dual, bool(io.disk))
            self.assertEqual([x[-1] for x in trial.readers[1].levels[:2]], [1, 0])
