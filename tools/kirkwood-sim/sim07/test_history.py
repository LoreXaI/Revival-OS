# SPDX-License-Identifier: GPL-3.0-or-later
import json
import unittest
from unittest.mock import patch

from sim07.history import report


class History(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.h = report()

    def test_locked(self):
        self.assertEqual(self.h, json.loads(json.dumps(self.h, allow_nan=False)))
        self.assertFalse(any(self.h[x] for x in ("fit_allowed", "independent", "promotion")))
        with patch("sim07.history.Path.read_bytes", return_value=b"{}"):
            with self.assertRaisesRegex(ValueError, "extract changed"):
                report()

    def test_sim05(self):
        h = self.h["sim05"]
        self.assertEqual(h["synthetic_median_sign_changes_ns"]["high"],
                         [[400000, 402000], [404000, 406000]])
        rows = [r for r in h["validation"] if r["load"].endswith("free") and
                r["rx_us"] == 500 and r["metric"] == "irq_eth_per_s"]
        self.assertEqual(len(rows), 1)
        self.assertAlmostEqual(rows[0]["mape_pct"], 1.478, places=3)
        self.assertEqual((rows[0]["opposite"], rows[0]["pairs"]), (2,3))

    def test_k6(self):
        h = self.h["k6"]
        self.assertEqual(h["rounded_cells"]["8"]["8 MiB"]["abs_error_s"],
                         dict(linear=.2, k4=.2, sim06=2.5))
        self.assertEqual([r["opposite"] for r in h["aggregate_delta_MiB_s"].values()], [True,True])

    def test_qk(self):
        h = self.h["qk01"]
        self.assertTrue(h["guest_invariants"])
        self.assertFalse(h["temporal_validation"] or h["rc8_comparable"])
        self.assertEqual([(r["direction"], r["metric"]) for r in h["rc8_references"] if r["worse"]],
                         [("put", "recheck_MiB_s")])
        self.assertEqual(h["synthetic_wait_ns"]["positive"], 34)

    def test_94(self):
        for metric, mape in (("irq", 7.04), ("polls", 6.57)):
            scores = self.h["eth06_94"]["metrics"][metric]["scores"]
            self.assertAlmostEqual(scores["point"]["mape_pct"], mape, places=2)
            self.assertEqual(scores["point"]["inversions"], 2)
            self.assertGreater(scores["baseline"]["mae"], scores["point"]["mae"])

    def test_95(self):
        h = self.h["eth06_95"]
        self.assertEqual(h["diagnostic"], [5,6,9])
        self.assertEqual(h["unstarted"], [10,11,12])
        self.assertEqual(h["accepted"], [1,2,3,4,7,8])
        self.assertIsNone(h["mixed_contrasts"])
        self.assertIsNone(h["smb_contrasts"])
        self.assertEqual(h["rx"]["busy_ms"]["opposite"], ["rx"])
        self.assertEqual(h["partial_smb_gap_ns"]["7"]["absolute"], 138668224)
