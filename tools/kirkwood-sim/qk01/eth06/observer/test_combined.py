# SPDX-License-Identifier: GPL-3.0-or-later
"""Run from qk01 with python3 -B -m unittest eth06.observer.test_combined."""
import unittest
from itertools import product

from . import combined as m


class Combined(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = m.anchors()
        cls.rows = {a:{p:m.trial(cls.base,m.PRIMARY,"central",p,a)
                       for p in m.PHASES} for a in m.ARMS}

    def test_design(self):
        plan = m.plan(self.base)
        self.assertFalse(plan["fit_allowed"])
        self.assertFalse(plan["deployment_allowed"])
        self.assertEqual(len(set(plan["arms"])),16)
        self.assertEqual(16*3*8*len(list(product(*m.CONTEXT.values()))),plan["windows"])
        self.assertEqual(m.PRIMARY,("solo",False,"spinning",False))
        self.assertEqual(6*m.AVOIDED[8]+m.AVOIDED[1],832)

    def test_null(self):
        for ctx in (m.PRIMARY,("free",True,"standby",True)):
            self.assertEqual(len({m.sweep.emit(m.trial(self.base,ctx,"null",9,a))
                                  for a in m.ARMS}),1)

    def test_sweep_reference(self):
        # Null retains the sweep timing and service, including clipped guard jobs.
        for phase in m.PHASES:
            r = m.sweep.trial(self.base,4,phase,50,100,0,1,8,"shell")
            t = m.trial(self.base,m.PRIMARY,"null",phase,"0000")
            for key in ("elapsed_ns","gap45_ns","busy_ns","worker_ns","guard_ns"):
                self.assertEqual(t[key],r[key])

    def test_budget(self):
        for ctx in product(*m.CONTEXT.values()):
            t = m.trial(self.base,ctx,"high",15,"0000")
            times = t["completions_ns"]
            self.assertEqual(len(set(times)),7)
            self.assertEqual(times,sorted(times))
            self.assertEqual(times[4]-times[3],t["gap45_ns"])
            self.assertEqual(t["elapsed_ns"],t["busy_ns"]+t["idle_ns"])
            self.assertEqual(t["busy_ns"],sum(t["cpu_ns"].values()))
            self.assertEqual("storage" in t["cpu_ns"],ctx[2]=="spinning")
            self.assertEqual("dashboard" in t["cpu_ns"],ctx[1])
            self.assertEqual(t["slack10_ns"]>=0,t["rate_MiB_s"]>=10)
            self.assertEqual(t["nfs_4s_MiB"]==0,ctx[0]=="solo")
            self.assertLessEqual(t["nfs_4s_MiB"],t["nfs_MiB"])
            self.assertLessEqual((49+t["nfs_MiB"])*m.MIB*8,t["elapsed_ns"])
            if ctx[0]=="cap8":
                self.assertLessEqual(t["nfs_4s_MiB"],32)

    def test_worker(self):
        for a,g in self.rows.items():
            ref = self.rows["0000"][1]["worker_ns"]
            saved = 832*20000*int(a[1])+int(a[0])*sum(
                int(m.median(self.base["direct_pairs_ns"][str(s)])) for s in m.SIZES)
            self.assertEqual({y["worker_ns"] for y in g.values()},{ref-saved})

    def test_pairs(self):
        r = m.summarize(self.rows)
        self.assertEqual({v["n"] for v in r["marginal"].values()},{64})
        self.assertEqual(r["marginal"]["reuse"]["delta"]["worker_ns"],[-16640000]*3)
        self.assertEqual(r["marginal"]["optimized_services"]["delta"]["worker_ns"],[0]*3)
        self.assertEqual(r["arms"]["0000"]["versus_0000"]["delta"]["speed_pct"],[0]*3)
        g = dict(self.rows["0110"])
        del g[5]
        with self.assertRaises(ValueError):
            m.summarize({**self.rows,"0110":g})

    def test_reject(self):
        for p,a in [(6,"1000"),(1,"0002")]:
            with self.assertRaises(ValueError):
                m.trial(self.base,m.PRIMARY,"central",p,a)
