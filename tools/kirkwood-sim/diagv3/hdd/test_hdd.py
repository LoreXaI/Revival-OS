# SPDX-License-Identifier: GPL-3.0-or-later
from unittest import TestCase

from . import Case, M, overlap, pair, scenario
from .native import from_dose


class HDD(TestCase):
    def test_equal_totals_different_overlap(self):
        for start, expected in ((0, 5), (5, 0)):
            r = overlap([(0, 0, 5), (1, start, start+5)], 10)
            self.assertEqual((r["both_ns"], r["union_ns"]), (expected, 10-expected))
        r = overlap([(0, 0, 9), (0, 2, 4), (1, 3, 10)], 7)
        self.assertEqual((r["both_ns"], r["union_ns"]), (4, 7))

    def test_unused_second(self):
        r = scenario(Case(stop=M))
        self.assertGreater(r["sectors"][1], 0)
        self.assertEqual(r["data"]["both_ns"], 0)
        self.assertEqual(r["tail_ns"], [None]*4)
        self.assertGreater(r["drain_ns"], 0)

    def test_balance(self):
        for kwargs, gain in (({}, True), (dict(rates=(80, 40)), False),
                             (dict(seek_ms=48), False)):
            p = pair(Case(**kwargs))
            b = p["rr"]
            self.assertEqual(p["saved_ns"] > 0, gain)
            self.assertEqual(p["single"]["end_ns"] - b["end_ns"], p["saved_ns"])
            self.assertGreater(b["data"]["both_ns"], 0)
            self.assertLessEqual(b["data"]["both_ns"], b["tags"]["both_ns"])
            self.assertLessEqual(b["tags"]["both_ns"], b["issue"]["both_ns"])

    def test_discontinuity(self):
        r = scenario(Case(cache=4*M))
        self.assertGreater(sum(r["jumps"]), 0)
        self.assertEqual(sum(r["seek"]), 0)
        self.assertEqual(scenario(Case(extent=4*M, gap=4*M))["sectors"][1], 0)
        with self.assertRaises(ValueError):
            scenario(Case(origin=4))

    def test_reader(self):
        r = scenario(Case(background="probe"))
        self.assertEqual(r["rival_n"], 16)
        self.assertGreater(r["probe_max_ns"], 0)
        self.assertGreater(r["ready_out_of_order_KiB"], 0)
        self.assertLessEqual(r["last_useful_done_ns"], r["end_ns"])

    def test_aggregate(self):
        d = dict(errors=[], source_sha256="b"*64, elapsed_ns=10**9, delivered_B=2**20,
                 ra_KiB=128, values=dict(busy_ms_MiB=13),
                 drained=dict(rd0=dict(reads=1, sectors=1024), rd1=dict(reads=2, sectors=1024),
                              md0=dict(sectors=2048), parent0=dict(sectors=1024)))
        r = from_dose(d)
        self.assertEqual(r["member_reads_MiB"], 3)
        self.assertEqual(r["MiB_s"], 1)
        for k in ("overlap_ns", "seek", "completion_order"):
            self.assertIsNone(r[k])
        for changes in (dict(errors=["failed"]), dict(elapsed_ns=0),
                        dict(values=dict(busy_ms_MiB=float("nan")))):
            with self.assertRaises(ValueError):
                from_dose({**d, **changes})
