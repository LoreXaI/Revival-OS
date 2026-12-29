"""Public replay and negative controls for mixed96-02."""
import json
from pathlib import Path
import unittest

from owned import reduce


class Veto(unittest.TestCase):
    def setUp(self):
        path = Path(__file__).resolve().parents[2] / "wiki/docs/testing/evidence/raid1-opt-01/v3/owned.json"
        self.record = json.loads(path.read_bytes())
        self.d = self.record["data"]

    def test_idle_only(self):
        self.assertEqual(reduce(self.d), self.record["result"])
        self.assertFalse(reduce(self.d)["timing_eligible"])

    def test_unmatched_generation(self):
        self.d["edge_protection"]["receipt_id"] = self.d["before_id"]
        with self.assertRaisesRegex(ValueError, "generation"):
            reduce(self.d)

    def test_application_clock(self):
        self.d["edge_cs"][0] -= 50
        with self.assertRaisesRegex(ValueError, "child timing"):
            reduce(self.d)

    def test_missing_return(self):
        self.d["hooks"].remove("post idle")
        with self.assertRaisesRegex(ValueError, "hooks"):
            reduce(self.d)

    def test_get_impossible(self):
        self.d["phase"] = "window"
        with self.assertRaisesRegex(ValueError, "provenance"):
            reduce(self.d)
