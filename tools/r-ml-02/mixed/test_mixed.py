"""Portable replay checks, including negative controls."""
import copy
import json
import os
from pathlib import Path
import unittest
import report


class TestMixed(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sample = Path(os.environ.get("MIXED_SAMPLES",
            Path(__file__).resolve().parents[3] / "wiki/docs/testing/evidence/r-ml-02/v1/mixed_samples.json"))
        cls.b = json.loads(sample.read_text())

    def test_completeness(self):
        r = report.report(self.b)
        self.assertEqual((len(r["rows"]),len(r["comparisons"]),len(r["services"])),(128,96,12))
        self.assertTrue(all(x["md_read_sectors"]==0 for x in r["services"] if x["service"]=="RAM311"))
        self.assertTrue(all(x["md_read_sectors"]>=16384 for x in r["services"] if x["service"]=="SMB311"))

    def test_bad_kit(self):
        b = copy.deepcopy(self.b[0])
        b["start"]["kit"]["note"] = "0"*64
        with self.assertRaises(ValueError):
            report.mixed(b)

    def test_mutations(self):
        for label in ("MAP","CELL","GATES","JOB","PROGRESS","COUNTS","YIELDS"):
            with self.subTest(field=label):
                b = copy.deepcopy(self.b[0])
                i = next(i for i,s in enumerate(b["records"]) if s.startswith(label+" "))
                b["records"][i] = label+" -1"
                with self.assertRaises(ValueError):
                    report.mixed(b)

    def test_transport(self):
        b = copy.deepcopy(self.b[-1])
        b["records"][-1] = "DELIVERY WRONG"
        with self.assertRaises(ValueError):
            report.transport(b)
