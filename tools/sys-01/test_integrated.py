# SPDX-License-Identifier: GPL-3.0-or-later
"""Cross-check the archived guest accounting without QEMU or private data."""
from collections import Counter
import json
from pathlib import Path
import unittest

from integrated_lifetimes import report

ROOT = Path(__file__).resolve().parents[2]/"wiki/docs/testing/evidence/sys-01/operational-v1"


class TestBoots(unittest.TestCase):
    def test_exposure(self):
        snap = json.loads((ROOT/"lifetimes.json").read_bytes())
        lifetimes = report(snap)
        self.assertEqual(lifetimes, json.loads((ROOT/"lifetimes-report.json").read_bytes()))
        records = json.loads((ROOT/"integrated.json").read_bytes())["cases"]
        self.assertEqual(set(records), set(lifetimes["cases"]))
        totals = Counter()
        for case, boot in lifetimes["cases"].items():
            totals.update(boot["counts"])
            with self.subTest(case=case):
                window = records[case]
                self.assertEqual(snap[case]["pins"], window["console_trace_sha256"])
                self.assertEqual(sum(boot["counts"].values()), sum(boot["exec_starts"].values()))
                self.assertEqual(boot["receipts"], boot["modes"]["normal"])
                self.assertEqual(boot["expired"] + boot["policy_mismatch"], 0)
                self.assertFalse(window["markers_at_snapshot"])
                self.assertLessEqual(window["max_publication_age_s"], 75)
                self.assertEqual(window["counts"].get("fan_fallback", 0), 0)
                arm = case.split("-")[1]
                target = [30, 6] if arm in ("web","both") else [36, 8]
                self.assertEqual(window["web"]["patterns"], [target+[1, 2, window["web"]["cycles"]]])
                allowed = {"12","22"} if arm in ("fan","both") else {"15","31"}
                self.assertLessEqual(set(window["thermal_tasks"]), allowed)
                self.assertEqual(sum(window["thermal_tasks"].values()), window["pic_cycles"])
        self.assertEqual(sum(totals.values()), 207)
        self.assertEqual(sum(n for k,n in totals.items() if ".receipt." in k), 161)
        self.assertEqual(sum(n for k,n in totals.items() if k.endswith(".rc75")), 37)
        self.assertEqual(sum(n for k,n in totals.items() if k.endswith(".censored")), 9)
