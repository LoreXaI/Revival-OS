# SPDX-License-Identifier: GPL-3.0-or-later
import unittest

from pathlib import Path

from mem03.compare_notify import passed, stats
from mem03.experiment import POLICIES, design, historical, replay, run, stream
from mem03.notify import BUDGET, Check, Costs, Policy, Stream, TICK


class Notification(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = Path(__file__).resolve().parents[4]/"wiki/docs/testing/evidence/qk01"
        cls.points = replay(cls.root)
        cls.case = dict(next(design(False)), load=100, shared=100)

    def simulate(self, policy, costs=Costs(), s=None):
        instance = Check(s or stream(self.case), costs, policy, self.points["cpu"][0],
                         self.points["dma0"][0], trace=True)
        return instance.run(), instance.trace

    def test_baseline(self):
        self.assertEqual(historical(self.root), [240,180,144,117])

    def test_single_descriptor_balance(self):
        s = Stream((0,), (), 0, ())
        a, t = self.simulate(Policy(), Costs(scan=0, queue=0, extra=0), s)
        self.assertEqual(a["both_end_ns"], round(self.points["dma0"][0]["wall_ns"]))
        self.assertEqual(a["irqs"], 1)
        self.assertEqual([x[-1] for x in t], ["submitted","engine","done","released_callback",
                                              "worker","complete"])

    def test_wakeup_inside_quantum(self):
        for costs in (Costs(shared=100), Costs(shared=100, scan=12000, cache=2500)):
            p = Policy(2,8,TICK,True)
            a, _ = self.simulate(p, costs)
            self.assertLessEqual(a["peak_cpu"], BUDGET)
            self.assertEqual(a["peak_cpu"], 29000)
            self.assertLess(a["wakes"], a["turns"])
            self.assertEqual(a["callbacks"],32)

    def test_starved_threshold(self):
        for q in (1,2):
            a, _ = self.simulate(Policy(q,8,TICK), Costs(), Stream((0,)*7, (), 0, ()))
            self.assertLessEqual(a["peak_batch"], q)
            self.assertGreaterEqual(a["expired"], 4)
            self.assertEqual(a["retired"],0)
            self.assertEqual(a["callbacks"],7)
            self.assertGreater(a["work_end_ns"], 3*TICK)

    def test_shared_pending_and_distinct_callbacks(self):
        # Both descriptors complete under a synthetic 40 us critical interval.
        s = Stream((0,0), (), 0, ())
        # Advance the first IRQ-off boundary to 21 us for this witness.
        def audit(latch):
            inst = Check(s,Costs(),Policy(2,2,0,False,latch),
                         self.points["cpu"][0],self.points["dma0"][0])
            inst.c.at(21000, "other", lambda: inst.job("mask","irq",40000,lambda:None))
            return inst.run()
        a,b = audit(False),audit(True)
        self.assertEqual((a["irqs"],b["irqs"],b["peak_cleanup"],b["callbacks"]),(2,1,2,2))
        self.assertEqual(a["cpu_ns"]-b["cpu_ns"],a["irq_ns"]-b["irq_ns"])

    def test_real_q_and_credit(self):
        a, _ = self.simulate(Policy(1,8,TICK,True),Costs(shared=100,scan=0))
        self.assertEqual((a["peak_q"],a["peak_batch"],a["payload_B"]//(3*4096)), (1,8,8))
        self.assertEqual(a["armed"], a["canceled"]+a["expired"])
        self.assertEqual(a["payload_B"],8*3*4096)

    def test_limits_and_independent_inputs(self):
        for q in (0,4,8):
            with self.assertRaises(ValueError):
                Policy(q,2)
        for x,y in zip(design(False),design(True),strict=True):
            self.assertNotEqual(stream(x).stripes, stream(y).stripes)

    def test_no_savings_without_shared_cost(self):
        x = dict(self.case,shared=0,flow="burst",cesa=True)
        out = run(x,self.points,list(POLICIES))["results"]
        for key,p in POLICIES.items():
            r = stats(x,key,out)
            if not p.collect:
                self.assertGreaterEqual(r["single_cpu_ns"],0)
            self.assertEqual(out[key]["callbacks"],31)
            self.assertLessEqual(out[key]["peak_cpu"],BUDGET)
            self.assertFalse(passed(dict(out[key],app_p95=out[key]["app_p95"]+1),out[key]))
