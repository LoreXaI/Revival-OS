# SPDX-License-Identifier: GPL-3.0-or-later
"""Validate the sealed guest calendars, including failure on mixed clocks."""
import json
from pathlib import Path
from unittest import TestCase

from . import storage_cost as cost


class StorageCost(TestCase):
    def setUp(self):
        path = Path(__file__).resolve().parents[6] / "wiki/docs/testing/evidence/eth06/sata-v1/prices.json"
        self.data = json.loads(path.read_bytes())
        self.rows = self.data["cases"]

    def test_scopes(self):
        result = cost.report(self.data)
        self.assertFalse(result["fit_allowed"])
        self.assertFalse(result["physical"])
        for name, total in (("idle", -94), ("load", 9)):
            observed = result["fix_minus_stock"][name]
            self.assertEqual(observed["tracked_tasks"], -58)
            self.assertEqual(observed["total_tasks"], total)

    def test_mixed(self):
        for key in ("fit_allowed", "physical"):
            with self.assertRaises(ValueError):
                cost.report({**self.data, key: True})

    def test_duplicate(self):
        self.rows["reference"] = self.rows["stock"]
        with self.assertRaises(ValueError):
            cost.report(self.data)

    def test_lost(self):
        del self.rows["reference"]["birth_bins"]["storage"]
        with self.assertRaises(ValueError):
            cost.report(self.data)

    def test_misplaced_load(self):
        self.rows["work-ref"]["worker"] = None
        with self.assertRaises(ValueError):
            cost.report(self.data)
