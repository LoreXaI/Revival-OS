# SPDX-License-Identifier: GPL-3.0-or-later
import unittest

from . import gate, paired
from .__main__ import read


class Offline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = read("paired")
        cls.results = paired.report(cls.data)

    def test_blind(self):
        for c in gate.plan(True)[1:]:
            p = gate.predict(c, True)
            if c["step"] <= 16 or c["delay_us"] == 12000:
                self.assertEqual(p, c["offset"] if c["delta"] <= 0 else c["size"])
            if c["delta"] == 0 and c["step"] == 17 and c["delay_us"] == 0:
                self.assertEqual(p, c["size"])

    def test_boundary(self):
        r = self.results["edge"]
        self.assertEqual(
            (r["all"]["static"], r["all"]["alloc"], r["all"]["n"]), (41, 62, 66)
        )
        self.assertEqual(r["long"]["alloc"], 22)
        self.assertEqual(r["by_delay"]["1200"]["alloc"], 18)
        self.assertEqual(r["early"]["partial_with_ack"], 4)

    def test_copy(self):
        paused, ready = self.results["confirm"]
        self.assertFalse(paused["controls"]["progress"])
        self.assertTrue(all(ready["controls"].values()))
        self.assertEqual(ready["wins"], 6)
        self.assertTrue(4.99 < ready["change_pct"]["blocks250"] < 5)
        self.assertFalse(ready["passed"])
        self.assertTrue(self.results["mirror"][1]["passed"])
        self.assertFalse(paused["passed"])

    def test_rank(self):
        self.assertEqual(paired.p95(list(range(1, 25))), 23)

    def test_wrong_order(self):
        rows = self.results["confirm"][0]["rows"].copy()
        rows[1] = rows[2]
        with self.assertRaises(ValueError):
            paired.compare(rows, False)

    def test_damage(self):
        sample = self.data["gate"]
        row = sample["rows"][0]
        changed = sample | {
            "rows": [
                row | {"trace": row["trace"] | {"unique_B": 1}},
                *sample["rows"][1:],
            ]
        }
        with self.assertRaises(ValueError):
            paired.predictions(changed, False)

    def test_interactive(self):
        for name, count in (("interactive", 24), ("relax", 12)):
            for c in self.results[name]:
                self.assertTrue(c["controls"]["coverage"])
                self.assertFalse(c["passed"])
                for row in c["rows"]:
                    self.assertLessEqual(row["on_time"] + row["backlog"], count)
        self.assertTrue(all(all(c["controls"].values()) for c in self.results["relax"]))

    def test_late_get(self):
        row = self.data["interactive"]["rows"][0]
        tx, rx = row["results"]
        altered = row | {"results": [tx, rx | {"sent1": 0}]}
        with self.assertRaises(ValueError):
            paired.measure(altered, True)
