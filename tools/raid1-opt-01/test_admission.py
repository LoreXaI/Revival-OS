"""Negative controls for the pre-ARM stop and the external release receipts."""
import json
from pathlib import Path
import unittest
from admission import reduce


class Admission(unittest.TestCase):
    def setUp(self):
        file = Path(__file__).resolve().parents[2] / "wiki/docs/testing/evidence/raid1-opt-01/v5/prearm.json"
        self.record = json.loads(file.read_bytes())
        self.d = self.record["data"]

    def test_idle_only(self):
        self.assertEqual(reduce(self.d), self.record["result"])
        self.assertFalse(reduce(self.d)["check_started"])

    def test_no_scope_release(self):
        self.d["recovery"][1].pop()
        with self.assertRaisesRegex(ValueError, "scope"):
            reduce(self.d)

    def test_changed_attributes(self):
        self.d["age_s"][1] -= 1
        with self.assertRaisesRegex(ValueError, "attributes"):
            reduce(self.d)

    def test_no_pc_return(self):
        self.d["pc_release"] = ""
        with self.assertRaisesRegex(ValueError, "pc"):
            reduce(self.d)
