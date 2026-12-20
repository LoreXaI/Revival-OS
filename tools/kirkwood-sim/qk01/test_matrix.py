# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic durations, including a coarse marker and an unobservable common interval."""
import unittest
if __package__:
    from .ram import matrix as m
else:
    from ram import matrix as m


def example():
    return dict(nic="TX", verified=True, nic_begin_barrier=True,
                cpu_ticks=[30,0,20,40,10,0,0,0], outer_uptime_ns=14_000_000_000, post_tx_ns=2_000_000_000,
                sectors=dict(md=0,member0=0,member1=0), tasks=[
                    dict(work="nic", start_ns=1_000_000_000, end_ns=13_000_000_000,
                         cpu_ns=None, useful_B=24*m.MIB),
                    dict(work="cesa", start_ns=0,end_ns=500_000_000,
                         cpu_ns=250_000_000, useful_B=8*m.MIB+80)])


class Matrix(unittest.TestCase):
    def test_explicit_bounds(self):
        row = example()
        self.assertEqual(m.intersection(row),dict(min_ns=500_000_000,max_ns=500_000_000))
        row["post_tx_ns"] = 800_000_000
        self.assertEqual(m.intersection(row),dict(min_ns=290_000_000,max_ns=500_000_000))
        row["post_tx_ns"] = 10
        self.assertEqual(m.intersection(row),dict(min_ns=0,max_ns=500_000_000))
        with self.assertRaises(ValueError):
            m.intersection(dict(row,nic_begin_barrier=False))

    def test_multiple_workloads(self):
        row = example()
        row["tasks"].append(dict(work="sata", start_ns=100_000_000,end_ns=10_100_000_000,
                                 useful_B=80*m.MIB, cpu_ns=90_000_000))
        row["tasks"].append(dict(work="copy", start_ns=400_000_000,end_ns=3_000_000_000,
                                 useful_B=512*m.MIB, cpu_ns=700_000_000))
        self.assertEqual(m.intersection(row),dict(min_ns=100_000_000,max_ns=100_000_000))
        data = dict(schema="bus-matrix-v1", source_kind="physical",fit_allowed=False,
                    samples=[dict(row,id=str(i)) for i in range(3)])
        group=m.summarize(data)["groups"]["TX+cesa+copy+sata"]
        self.assertEqual(group["sata"]["useful_MiB_s"],8)
        self.assertEqual(group["median_busy_pct"],50)
        self.assertTrue(all(group["sectors_balanced"]))
        self.assertIsNone(group["nic"]["cpu_ns_per_B"])
        with self.assertRaises(ValueError):
            m.summarize(dict(data,samples=data["samples"][:-1]))
        with self.assertRaises(ValueError):
            m.summarize(dict(data,samples=data["samples"]*2))
        with self.assertRaises(ValueError):
            m.summarize(dict(data,fit_allowed=True))
        with self.assertRaises(ValueError):
            m.intersection(dict(row,outer_uptime_ns=13_000_000_000,post_tx_ns=14_000_000_000))

    def test_published_plan(self):
        import json
        from pathlib import Path
        folder = Path(__file__).resolve().parents[3]/"wiki/docs/testing/evidence/qk01/bus-v1"
        table = json.loads((folder/"matrix.json").read_text())
        m.check_plan(table)
        groups = m.summarize(table)["groups"]
        self.assertEqual(len(groups),8)
        self.assertTrue(all(all(row["sectors_balanced"]) for row in groups.values()))
        self.assertTrue(all(i["min_ns"]>0 for i in groups["TX+cesa+copy+sata"]["intersections"]))
        table["samples"].reverse()
        with self.assertRaises(ValueError):
            m.check_plan(table)
