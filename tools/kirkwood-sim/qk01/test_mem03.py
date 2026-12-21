# SPDX-License-Identifier: GPL-3.0-or-later
"""MEM-03 accounting and matched scenario tests."""
from collections import Counter
from pathlib import Path
import tempfile
import unittest

from mem03.model import PathCost, simulate, split
from mem03.probe import plan
from mem03.reduce import design, pairs
from mem02.dma.replay import KernelTable
from mem02.dma import contract as c

ROOT = Path(__file__).resolve().parents[3] / "wiki/docs/testing/evidence/qk01"


class Work(unittest.TestCase):
    def test_isolated_qd1_reproduces_all(self):
        for profile in ("X0D", "X1D"):
            table = KernelTable(ROOT/"xor-v1/physical.json",profile)
            for op, size, mode in table.index:
                if mode == "cpu":
                    continue
                for d in table.cost(op,size,mode):
                    for share in (0,10,40,100):
                        path = split(d,share)
                        result = simulate(3000, path, count=2, load=0)
                        self.assertEqual(result["work_end_ns"], 2*round(d["wall_ns"]))
                        self.assertEqual(result["overlap_ns"], 0)

    def test_overlap_not_added_to_elapsed(self):
        # 50 ns app job released at t=10 and completely hidden by one 80 ns transfer.
        r = simulate(100,PathCost(10,80,5,5), count=1, phase=10, load=50)
        self.assertEqual((r["overlap_ns"],r["both_end_ns"],r["app_done"]),(50,100,1))
        self.assertEqual(r["idle_ns"],30)
        self.assertEqual(r["retired"],1)
        self.assertEqual(r["app_p95"],50)

    def test_wave_reclaims_only_after_last_callback(self):
        w = simulate(10,PathCost(10,80,5,5),count=2,depth=2,load=0)
        r = simulate(10,PathCost(10,80,5,5),count=2,depth=2,load=0,policy="rolling")
        self.assertEqual(w["work_end_ns"],185)
        self.assertEqual(r["work_end_ns"],180)
        self.assertEqual(w["engine_ns"],160)
        self.assertEqual(w["engine_wait_ns"],70)

    def test_preemption(self):
        r = simulate(100,PathCost(5,20,10,5),count=1,phase=10,load=80)
        self.assertEqual(r["dispatch_p95"],0)
        self.assertEqual(r["app_p95"],90)
        self.assertEqual(r["overlap_ns"],15)

    def test_no_async(self):
        for d in (1,2,4,8):
            for policy in ("wave","rolling"):
                a = simulate(100,PathCost(50,0,20,30),depth=d,load=100,policy=policy,count=9)
                self.assertEqual(a["app_total_overlap_ns"],0)
                self.assertEqual(a["reserved"],d)
                self.assertEqual(a["payload_B"],d*4096*4)
                self.assertEqual(a["both_end_ns"],1800)

    def test_fixed_application(self):
        a = simulate(100,load=25,phase=50, count=4)
        b = simulate(100,load=25,phase=50, count=4,cpu_scale=50)
        self.assertEqual(b["cpu_work_ns"],200)
        self.assertEqual(b["app_ns"],100)
        self.assertEqual(b["both_end_ns"],375)
        self.assertGreater(a["both_end_ns"],b["both_end_ns"])

    def test_speed_can_hide_lost_service(self):
        from mem03.depth import deltas
        ref = dict(both_end_ns=1100, app_p95=50, work_end_ns=1000, app_ns=120)
        trial = dict(both_end_ns=1000, app_p95=80, work_end_ns=900, app_ns=100)
        changes = deltas(trial, ref)
        self.assertAlmostEqual(changes["speed_pct"], 10)
        self.assertEqual(changes["faster_less_app"], 1)
        self.assertEqual(changes["faster_higher_p95"], 1)
        self.assertEqual(changes["faster_later_work"], 0)
        self.assertEqual(deltas(ref, ref)["faster"], 0)

    def test_busy_bound_and_fixed_release(self):
        from mem03.check_p import PERIOD
        # The control occupies the core for the whole interval including the scan.
        a = simulate(PERIOD, scalar_ns=36_000, count=3, load=25)
        b = simulate(PERIOD, scalar_ns=19_000, count=3, load=25)
        self.assertEqual(a["cpu_work_ns"],108_000)
        self.assertEqual(b["cpu_work_ns"],57_000)
        self.assertEqual(a["overlap_ns"],0)
        self.assertEqual(b["both_end_ns"],110_000)
        self.assertEqual(a["both_end_ns"],138_000)
        with self.assertRaises(ValueError):
            simulate(PERIOD,PathCost(1,2,3,4),scalar_ns=4)

    def test_deferred_publication(self):
        from mem03.lifetime import audit, exercise
        self.assertEqual(audit(), dict(clean=18, stop_orders=36, callback_before_last_put=6))
        for order in (("return", "worker"), ("callback", "worker"),
                      ("return", "stop", "callback", "worker")):
            self.assertEqual(exercise(order)[:2], (None, True))
        with self.assertRaises(ValueError):
            exercise(("callback", "callback"))

    def test_design(self):
        rows = Counter(r[7] for r in design())
        self.assertEqual(dict(rows),dict(cpu=648,dma0=33696,dma1=33696))
        with tempfile.TemporaryDirectory() as d:
            f = Path(d)/"missing"
            f.write_text("bad\n")
            with self.assertRaises(ValueError):
                list(pairs(f))

    def test_balanced_physical_plan(self):
        p = plan.reduced()
        self.assertFalse(p["fit_allowed"])
        cells = p["cases"]
        self.assertEqual(len(cells),48)
        counts = Counter()
        for i,row in enumerate(cells):
            mode,op,size,n,offset,reuse,depth = row["command"].split()
            self.assertEqual((reuse,offset),("reuse8","00"))
            self.assertEqual(row["phase"], "pilot" if i<12 else "matrix")
            self.assertLessEqual(int(n)*int(size),64*c.MIB)
            if i>=12:
                counts[op,size,mode,depth,i%3]+=1
        self.assertEqual(len(counts),36)
        self.assertEqual(set(counts.values()),{1})


if __name__=="__main__":
    unittest.main()
