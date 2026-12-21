# SPDX-License-Identifier: GPL-3.0-or-later
"""Validate the public thermal observations without requiring identical polling counts."""
import json
from pathlib import Path
import unittest

from thermal_equivalence import ROOT, decisions

DOC = ROOT/"wiki/docs/testing/evidence/sys-01"
OBS = json.loads((DOC/"thermal-v1/thermal.json").read_bytes())
GRID = json.loads((DOC/"operational-v1/integrated.json").read_bytes())["cases"]


class Thermal(unittest.TestCase):
    def test_decisions(self):
        self.assertEqual(decisions(), OBS["decisions"])

    def test_continuity(self):
        self.assertEqual(set(OBS["boots"]),set(GRID))
        for name, row in OBS["boots"].items():
            with self.subTest(case=name):
                case = GRID[name]
                self.assertEqual(row["source_sha256"], case["console_trace_sha256"])
                self.assertEqual(row["markers_ns"], case["bounds_ns"])
                lo, hi = row["markers_ns"]
                times = [lo,*row["pic_actions_ns"],hi]
                gaps = [b-a for a,b in zip(times,times[1:])]
                self.assertGreater(min(gaps), 0)
                self.assertEqual(max(gaps), row["max_pic_gap_with_edges_ns"])
                self.assertEqual(row["complete_cycles"], case["pic_cycles"])
                self.assertLess(row["max_completed_pic_process_ns"], 6_000_000_000)
                self.assertEqual(len(row["lookups"]),case["counts"]["fan_ok"])
                self.assertEqual(case["counts"].get("fan_fallback",0),0)
                ages = []
                samples = []
                for t,pub,p0,s0,p1,s1 in row["lookups"]:
                    self.assertTrue(lo < t*10**9 <= hi and 0 <= t-pub <= 75)
                    ages.append(t-pub)
                    for power,s in [(p0,s0),(p1,s1)]:
                        if name.startswith("standby"):
                            self.assertEqual((power,s),("standby","null"))
                        else:
                            self.assertEqual(power,"spinning")
                            self.assertTrue(0 <= t-int(s) <= 300)
                            samples.append(t-int(s))
                self.assertEqual(max(ages),case["max_publication_age_s"])
                self.assertEqual(max(samples, default=None),case["max_sample_age_spinning_s"])
