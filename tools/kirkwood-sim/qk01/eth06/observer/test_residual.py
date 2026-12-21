# SPDX-License-Identifier: GPL-3.0-or-later
"""Unit checks for attribution and component changes on the shared clock."""
import unittest
from . import residual as r
from . import combined as m


class Residual(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = m.anchors()

    def replay(self, context, arm="1111", phase=1):
        trace = {}
        x = m.trial(self.base, context[:4], context[4], phase, arm, trace=trace)
        self.assertEqual(x, m.trial(self.base, context[:4], context[4], phase, arm))
        return r.ledger(self.base, context, x, trace)

    def test_primary_budget(self):
        for arm, expected in (("0000", 1_866_209_092), ("1111", 1_744_503_645)):
            for phase in r.PHASES:
                c = self.replay(r.PRIMARY, arm, phase)
                self.assertEqual(c["tx_cpu"]+c["worker_extra"], expected)
                self.assertEqual(c["tx_residual"], 1_668_266_753)
                self.assertEqual(c["queue_link"], 0)
                self.assertEqual(c["elapsed"]-c["queue_cpu"],
                                 expected + 1_225_000_000 + 1_668_266_753 + 411_041_792)

    def test_fifo_partition(self):
        for context in r.CONTEXTS:
            c = self.replay(context)
            self.assertEqual(sum(c["queue_"+k] for k in r.OTHER), c["queue_cpu"])
            self.assertEqual(c["pressure_wait"] > 0, context[3])
            self.assertEqual(c["pressure_cpu"] > 0, context[3])
            self.assertEqual(sum(c[k] for k in r.PATH), c["elapsed"])
            self.assertEqual(sum(c[k] for k in r.CPU), c["busy"])

    def test_no_phantom_costs(self):
        x = m.trial(self.base, m.PRIMARY, "central", 1, "1111")
        for absent in ("pressure_cpu", "pressure_wait", "nfs", "dashboard"):
            self.assertEqual(x, r.perturb(self.base, r.PRIMARY, "1111", 1, absent, 10))

    def test_worker_and_wait_are_distinct(self):
        rows = [r.perturb(self.base, r.PRIMARY, "1111", 1, k, 10)
                for k in ("tx_cpu", "worker_extra", "stack_base", "tx_residual")]
        self.assertLess(rows[0]["worker_ns"], rows[1]["worker_ns"])
        self.assertEqual(rows[1]["worker_ns"], 1_744_503_645-49_000_000)
        self.assertEqual(rows[2]["cpu_ns"]["stack"], 1_102_500_000)
        self.assertEqual(rows[3]["cpu_ns"]["stack"], 1_225_000_000)
        self.assertEqual(rows[2]["worker_ns"], rows[3]["worker_ns"])

    def test_unknown_or_combined_lever_rejected(self):
        for pair in (("worker", 10), ("foo", 10), ("tx_cpu", 100), ("stack", -1)):
            with self.assertRaises(ValueError):
                r.perturb(self.base, r.PRIMARY, "1111", 1, *pair)

    def test_wrong_link_wait_fails(self):
        with self.assertRaises(ValueError):
            x = m.trial(self.base, m.PRIMARY, "central", 1, "1111")
            r.ledger(self.base, r.PRIMARY, x, {"link_wait_ns": 10**9, "queue_by_owner": {}})


class Transfer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from .reconcile import evidence, variants
        cls.samples = evidence()
        cls.profiles = {name:(a,b,mode) for name,a,b,mode in variants(m.anchors(),cls.samples)}

    def test_paired_residual(self):
        full = self.samples["8MiB_dst48"] + self.samples["8MiB_dst24"]
        self.assertEqual(len(full), 10)
        self.assertTrue(all(x["cpu_saved_ns"] > 0 for x in full))
        self.assertEqual(sum(x["residual_saved_ns"] > 0 for x in full), 6)

    def test_fourth_speed_rank(self):
        from .reconcile import compare
        c = compare(*self.profiles["frozen"])
        row = sorted(c["phases"],key=lambda p:p["pct"])[3]
        self.assertEqual(row["phase"], 3)
        self.assertEqual(row["saved_ns"]["worker"],105_065_447)
        self.assertEqual(row["saved_ns"]["queue"],-32_982_826)
        self.assertEqual(row["saved_ns"]["elapsed"],72_082_621)

    def test_variant_transfers_actual_durations(self):
        from .reconcile import run
        for dst in (48,24):
            for i,full in enumerate(self.samples[f"8MiB_dst{dst}"],1):
                left,right,_ = self.profiles[f"pair_dst{dst}_{i}"]
                for name,base,arm in (("stock",left,"0011"),("direct",right,"1011")):
                    s = run(base,arm,1,None)
                    tail = self.samples["1MiB_dst48"][0]
                    self.assertEqual(s["worker"]-490_000_000+s["delay"],
                                     6*full[name+"_wall_ns"]+tail[name+"_wall_ns"])

    def test_equal_wall_and_overlap(self):
        from .reconcile import compare
        for p in compare(*self.profiles["fixed_tx_wall"])["phases"]:
            d = p["saved_ns"]
            self.assertEqual(d["worker"],-d["delay"])
        for p in compare(*self.profiles["overlap_queue"])["phases"]:
            self.assertEqual(p["saved_ns"]["elapsed"],p["saved_ns"]["worker"])

    def test_no_extrapolation(self):
        row = m.trial(m.anchors(),m.PRIMARY,"central",1,"1011",overlap="both")
        self.assertLess(row["elapsed_ns"], m.COMMON)
        self.assertIsNone(row["nfs_4s_MiB"])
        self.assertIsNone(row["smb_4s_MiB"])

    def test_public_columns(self):
        import tempfile
        from pathlib import Path
        import csv
        base = m.anchors()
        ctx = ("cap8", True, "spinning", False, "central")
        raw = [m.trial(base, ctx[:4], ctx[4], i, "1111") for i in r.PHASES]
        record, changes = r.run_cell((base,ctx,"1111",raw))
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/"rows.csv"
            r.write_csv(p,[record])
            with p.open() as stream:
                row = next(csv.DictReader(stream))
        self.assertEqual((row["nfs"],row["dashboard"]),("cap8","True"))
        for k in ("dashboard","nfs"):
            self.assertGreater(float(row[k+"_ms_per_MiB"]),0)
        self.assertEqual(len(changes),14)
