# SPDX-License-Identifier: GPL-3.0-or-later
"""CPU progress uses completed hash updates, independently of SMB elapsed time."""

import json
import unittest

from . import smb


def synthetic():
    return {
        "base": [100, 1000, 1000],
        "digest": smb.guest.HASH,
        "cpu_ns": 500000000,
        "elapsed_ns": 1000000000,
        "edges": [
            [
                t,
                2 * t,
                t * 1000000 - 1,
                t * 1000000 + 1,
                1255,
                t * 4000,
                t * 500000,
                t * 1000000 + 100,
            ]
            for t in range(150, 1000, 100)
        ],
    }


class TestCommonTime(unittest.TestCase):
    def test_fixed_window(self):
        raw = synthetic()
        result = smb.measure(raw)
        self.assertEqual(result["blocks"], 800)
        self.assertEqual(result["hash_MiB"], 12.5)
        self.assertTrue(result["overlap"])
        raw["elapsed_ns"] *= 2
        self.assertEqual(smb.measure(raw)["blocks"], 800)

    def test_wrong_boundary(self):
        raw = synthetic()
        raw["edges"][4][2] = 550000001
        with self.assertRaises(ValueError):
            smb.measure(raw)

    def test_integrity(self):
        raw = synthetic()
        raw["digest"] = "0" * 64
        with self.assertRaises(ValueError):
            smb.measure(raw)

    def test_delayed_sample(self):
        raw = synthetic()
        raw["edges"][0][-1] += 21000000
        self.assertGreater(smb.measure(raw)["late_ms"], 20)

    def test_rx_accounting(self):
        raw = synthetic()
        raw["edges"][0][4] = 1000 + 209
        self.assertTrue(smb.measure(raw)["overlap"])
        # One or more ACKs alone cannot be mistaken for an SMB READ.
        raw["edges"][0][4] = 1000 + 5 * 46
        self.assertFalse(smb.measure(raw)["overlap"])

    def test_missing_overlap(self):
        raw = synthetic()
        for edge in raw["edges"]:
            edge[5] = 1000
        self.assertFalse(smb.measure(raw)["overlap"])

    def test_replay(self):
        data = json.loads(smb.PUBLIC.read_bytes())
        result = smb.report(data)
        self.assertEqual(len(result["runs"]), len(smb.ORDER))
        self.assertEqual([x["arm"] for x in result["runs"]], list(smb.ORDER))
        for item, verdict in zip(data["competition"], result["runs"], strict=True):
            edges = item["samples"]["edges"]
            self.assertEqual(verdict["blocks"], edges[4][1] - edges[0][1])
        data["competition"][0]["samples"]["index"] += 1
        with self.assertRaises(ValueError):
            smb.report(data)

    def test_replication(self):
        data = json.loads(smb.REPEAT.read_bytes())
        result = smb.report(data)
        self.assertEqual(result["order"], "ABAABBAABA")
        self.assertEqual(smb.plain.ORDER, smb.ORDER)
        self.assertEqual(result["initial_223_exclusions"], [0])
        self.assertTrue(all(r["requests_seen"] == [1] for r in result["runs"]))
        self.assertEqual(
            result["windows"][0]["change_pct"], result["change_pct"]["blocks"]
        )
        self.assertIsNone(result["windows"][-1]["change_pct"])
        del data["replication"]
        with self.assertRaises(ValueError):
            smb.report(data)
