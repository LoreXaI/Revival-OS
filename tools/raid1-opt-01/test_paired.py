"""Public cross-checks of the reader clock and per-policy contrasts."""
import json
from pathlib import Path
import unittest
from paired import review


class Paired(unittest.TestCase):
    def setUp(self):
        path = Path(__file__).resolve().parents[2] / "wiki/docs/testing/evidence/raid1-opt-01/v4/paired.json"
        self.record = json.loads(path.read_bytes())
        self.d = self.record["data"]

    def test_orders(self):
        rows = review(self.d)
        self.assertEqual(len(rows),32)
        self.assertEqual(rows,self.record["pairs"])
        for x in rows:
            delta = x["delta_pct"]
            if x["probe"]:
                self.assertEqual(delta["aligned_p95"],delta["prior_p95"])

    def test_no_drain(self):
        self.d["main.json"]["rows"][1]["done_ns"] = 1
        with self.assertRaisesRegex(ValueError,"interval bounds"):
            review(self.d)

    def test_missing_depth(self):
        self.d["grid.json"]["rows"][0]["depth"] = 3
        with self.assertRaisesRegex(ValueError,"thresholds"):
            review(self.d)

    def test_short(self):
        self.d["main.json"]["rows"][1]["sectors"] -= 1
        with self.assertRaisesRegex(ValueError,"sectors"):
            review(self.d)
