# SPDX-License-Identifier: GPL-3.0-or-later
"""Regression against the small public extract only."""
import json
from pathlib import Path
import unittest

from mem03.probe.count.contrast import contrast
from mem03.probe.count.forecast import predict

BASE = Path(__file__).resolve().parents[6]/"wiki/docs/testing/evidence/qk01"
TURN = BASE/"mem03-xor-turn-v1"


class TestPhysical(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((TURN/"qd.json").read_bytes())
        self.forecast = (TURN/"forecast.json").read_bytes()

    def test_preexisting_model(self):
        expected = predict(BASE/"xor-v1/physical.json")
        self.assertEqual(self.forecast, (json.dumps(expected, sort_keys=True, indent=2)+"\n").encode())
        result = contrast(self.data, self.forecast)
        self.assertIsNone(result["application_progress"])
        self.assertFalse(result["fit_allowed"])
        cells = result["cells"]
        self.assertEqual([x["qd2_before_cpu"] for x in cells],[0,3,3,3])
        self.assertEqual(sum(x["qd2_before_qd1"] for x in cells),12)
        self.assertEqual(sum(x["pending_twice"] for x in cells),7772)
        self.assertEqual(sum(x["waves"] for x in cells),7776)
        self.assertEqual([x["relation_to_v1"]["qd1"] for x in cells],
                         ["below","below","within","within"])
        for x in cells:
            counts = x["outer_counts"]
            self.assertEqual(counts["qd1"]["irq25"],counts["qd2"]["irq25"])

    def test_reject_edited_sources(self):
        with self.assertRaises(ValueError):
            contrast(self.data, self.forecast+b" ")
        self.data["rows"][13][self.data["fields"].index("verified")] = 1
        with self.assertRaises(ValueError):
            contrast(self.data, self.forecast)
