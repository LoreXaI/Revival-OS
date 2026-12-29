"""Regression tests for the fixed 2026 R-ML-02 archive, not new boot criteria."""
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import inspect_tails as t


class TestArchive(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = t.HERE.parents[2]/"wiki/docs/testing/evidence/r-ml-02/v1"
        cls.r = t.audit(cls.root)

    def test_denominators(self):
        rows = self.r["panels"]["rows"]
        self.assertEqual(len(rows),116)
        for group in self.r["panels"]["summary"]:
            n = 64 if group["job"] in ("spread","short") else 1024
            self.assertEqual(sum(group["exposure_by_100ms"].values()),n*group["n"])
            self.assertEqual(sum(group["starts_by_100ms"].values()),group["n"])
            self.assertEqual(sum(group["all_over5_by_100ms"].values()),
                sum(x["over5"] for x in rows if (x["panel"],x["job"])==(group["panel"],group["job"])))

    def test_trace(self):
        for r in self.r["trace"]:
            stages = sum(r[k] for k in ("before_submit_ms","submit_to_first_endio_ms",
                          "endio_to_wake_ms","wake_to_run_ms","run_to_verified_ms"))
            self.assertAlmostEqual(stages,r["total_ms"])
            self.assertLessEqual(r["preempted_within_before_ms"],r["before_submit_ms"])

    def test_mixed(self):
        for row in self.r["mixed"]["rows"]:
            for j in row["jobs"]:
                self.assertLessEqual(j["earliest_done_ms"],j["latest_done_ms"])
                if j["number"]==64:
                    self.assertEqual(j["earliest_done_ms"],j["latest_done_ms"])
        self.assertEqual([x["reader_peak_definitely_before_final"] for x in
                          self.r["mixed"]["summary"] if x["kind"] in (6,7)], [4,14])

    def test_missing_stamp(self):
        data = json.loads((self.root/"gate.json").read_text())
        record = next(z for z in data[0]["points"] if z[0]=="LAT")
        record.pop()
        with self.assertRaises((ValueError,RuntimeError)):
            list(t.rows_for(data,("gate",)))
