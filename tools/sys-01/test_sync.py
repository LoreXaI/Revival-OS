# SPDX-License-Identifier: GPL-3.0-or-later
import json
from pathlib import Path
import unittest

from sync_reduce import report
from collision_report import summarize

V = Path(__file__).resolve().parents[2]/"wiki/docs/testing/evidence/sys-01/sync-v1"


class Tests(unittest.TestCase):
    def setUp(self):
        self.rows=json.loads((V/"observations.json").read_text())
        self.faults=json.loads((V/"collisions.json").read_text())

    def test_exact(self):
        self.assertEqual(report(self.rows), json.loads((V/"results.json").read_text()))
        self.assertEqual(summarize(self.faults), json.loads((V/"faults.json").read_text()))

    def test_missing_arm(self):
        self.rows.pop("near-central")
        self.assertRaises(ValueError, report, self.rows)

    def test_missing_generation(self):
        lines=self.rows["near-central"]["lines"]
        lines[:]=[line for line in lines if " commit " not in line]
        self.assertRaises(ValueError,report,self.rows)

    def test_stale(self):
        lines=self.rows["near-ref"]["lines"]
        i=next(i for i,s in enumerate(lines) if s.startswith("QKF ") and int(s.split()[1])>90)
        data=lines[i].split()
        data[2]="0"
        lines[i]=" ".join(data)
        self.assertRaises(ValueError,report,self.rows)

    def test_coverage(self):
        lines=self.faults["central"]
        lines.remove(next(s for s in lines if " claim " in s))
        self.assertRaises(ValueError,summarize,self.faults)

    def test_false_success(self):
        lines=self.faults["ref"]
        lines[lines.index("SAME")]="CHANGED"
        self.assertRaises(ValueError,summarize,self.faults)
