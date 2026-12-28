# SPDX-License-Identifier: GPL-3.0-or-later
import json
import unittest
from hashlib import sha256

from . import delivery as g2


def witness():
    return {
        "schema": "sim07c-delivery-witness-v1",
        "fields": ["first_recv_ns", "first_recv_B", "last_recv_ns"],
        "origin": "synthetic",
        "cases": [
            {
                "scenario": scenario,
                "source": src,
                "points": [
                    [i * 1000000 + 499900000, 1448, i * 1000000 + 500000000]
                    for i in range(12)
                ],
                "rto": [0, 0],
                "rx_errors": [[0] * 4 for _ in range(2)],
                "retx": 0,
            }
            for src in (0, 1)
            for scenario in g2.SCENARIOS
        ],
    }


class DeliveryTest(unittest.TestCase):
    def test_instrument(self):
        self.assertEqual(
            sha256(g2.instrument().encode()).hexdigest(),
            "2e7a5e5b9500fcd2d1fcda96729c16adb0763484fa9087e906b62825072142f0",
        )
        self.assertEqual(len(set(g2.EXTRA)), 37)

    def test_startup_and_gaps(self):
        d = witness()
        d["cases"][1]["points"][3][2] += 420000
        r = g2.report(d)
        json.dumps(r, allow_nan=False)
        self.assertEqual(r["pauses_ge500ms"], 18)
        self.assertEqual(r["max_at_5"], 0)
        self.assertEqual(r["blocks"], 216)
        self.assertFalse(r["fit_allowed"])
        row = r["rows"][1]
        self.assertEqual(row["first_ns"], 499900000)
        self.assertEqual(row["max_gap_ns"], 500000000)
        self.assertEqual(row["max_at_block"], 1)
        self.assertEqual(row["before4_ns"], 900000)
        self.assertEqual(row["inside4_ns"], 520000)
        self.assertEqual(row["gap34_ns"], 1420000)
        self.assertEqual(row["gap45_ns"], 580000)
        self.assertEqual(row["gap35_ns"], 2000000)
        self.assertEqual(
            row["above_both_references"],
            {"gap34_ns": True, "inside4_ns": True, "gap35_ns": False},
        )
        d["cases"][8]["points"][3][2] += 420000
        self.assertFalse(g2.report(d)["rows"][1]["above_both_references"]["gap34_ns"])

    def test_exclusions(self):
        d = witness()
        d["cases"][5]["rto"][1] = 1
        d["cases"][6]["rx_errors"][0][3] = 1
        r = g2.report(d)
        self.assertEqual(r["clean"], 16)
        self.assertEqual(len(r["rows"]), 18)

    def test_malformed(self):
        for mutate in [
            lambda c: c.reverse(),
            lambda c: c[0]["points"].pop(),
            lambda c: c[0]["points"][1].__setitem__(0, 0),
            lambda c: c[1]["points"][0].__setitem__(1, 65536),
            lambda c: c[1]["rx_errors"].pop(),
        ]:
            d = witness()
            mutate(d["cases"])
            with self.assertRaises(ValueError):
                g2.report(d)
