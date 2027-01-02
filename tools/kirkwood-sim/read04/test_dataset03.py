# SPDX-License-Identifier: GPL-3.0-or-later
import unittest

from dataset import audit
from .dataset03 import M, build, read, windows


class Dataset03Tests(unittest.TestCase):
    def test_import(self):
        lots = read()
        campaign = build(lots)
        audit(campaign.data)
        self.assertEqual(len(campaign.data["runs"]), 14)
        self.assertEqual(len(campaign.data["configs"]), 4)
        self.assertEqual(len(campaign.data["windows"]), 28)
        self.assertEqual(len(campaign.data["decisions"]), 0)
        self.assertEqual(len({r["pair_id"] for r in campaign.data["runs"]}), 14)
        for r in campaign.data["runs"]:
            self.assertEqual((r["source_kind"], r["split"]), ("physical", "train"))
            self.assertIs(r["assumptions"]["fit_allowed"], False)
            self.assertIs(r["assumptions"]["validation_allowed"], False)
        for lot in lots:
            for src in lot["rows"]:
                first, rest = windows(src)
                self.assertEqual(first["end_ns"], rest["start_ns"])
                self.assertEqual(rest["end_ns"], src["elapsed_ns"])
                self.assertEqual(first["metrics"]["step_ns"], round(src["first_ms"]*1e6))
                self.assertAlmostEqual(rest["metrics"]["step_p99_ns"]/1e6, src["p99_ms"])
                for w in first, rest:
                    self.assertNotIn("cpu_ns", w["metrics"])
                    self.assertEqual(w["sample_counts"]["step"]*M, w["denominators"]["useful_bytes"])

    def test_wrong_interval(self):
        row = read()[0]["rows"][0]
        with self.assertRaises(ValueError):
            windows(dict(row, elapsed_ns=1))
