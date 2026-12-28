# SPDX-License-Identifier: GPL-3.0-or-later
import json
import unittest
from hashlib import sha256
from pathlib import Path

from . import b2 as b


class BurstTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = b.report()
        cls.m = cls.r["models"]
        cls.sample = cls.r["sources"][b.B2]

    def test_source_controls(self):
        plan = (
            Path(b.__file__).with_name("B2.md").read_bytes().split(b"\n## Risultati")[0]
        )
        self.assertEqual(sha256(plan).hexdigest(), b.PLAN)
        self.assertEqual(json.loads(json.dumps(self.r)), self.r)
        for key, row in self.r["sources"].items():
            self.assertEqual(row["base"], row["pc_data_in"])
            self.assertEqual(row["reverse_sent"], row["reverse_in"])
            if key != b.B2:
                self.assertEqual(row["target"], self.r["clean"])
        self.assertEqual(self.sample["timer_windows"]["210"], [42])
        self.assertEqual(self.sample["rto_time_ms"], 11)

    def test_discriminants(self):
        self.assertEqual(self.m["single_prompt"]["failed"], ["timeouts", "recoveries"])
        self.assertEqual(self.m["single_lost"]["failed"], ["reverse_gap"])
        self.assertEqual(self.m["single_held"]["min_flight"], 561)
        self.assertEqual(self.r["originals_return"]["data_gap"], 0)
        self.assertEqual(self.r["originals_return"]["dsack"], 526)
        self.assertRaises(ValueError, b.Burst, ((725, 1),))
        self.assertEqual(b.Burst(((1, 1), (3, 2))).events(3)["signal_slot"], 7)

    def test_15_and_retry(self):
        self.assertEqual(self.r["unit15_B"], 21720)
        self.assertEqual(self.m["groups15_1"]["projected"]["timeouts"], 36)
        self.assertEqual(self.m["groups15_1_low"]["projected"]["timeouts"], 1)
        for key in ["one_plus_one", "groups15_35", "uneven"]:
            self.assertEqual(self.m[key]["projected"], self.sample["target"])
            self.assertFalse(self.m[key]["grid"]["210"]["first_by_final_ms"])
        self.assertGreater((560 + 525) * b.WIRE, self.sample["two_largest_proxy_ns"][1])
        retry = self.r["same_read_retry"]
        self.assertEqual([e["remaining"] for e in retry["events"]], [1, 0])
        self.assertEqual(retry["projected"], self.sample["target"])
        self.assertEqual(list(retry["grid"]["210"]["first_by_final_ms"]), ["10"])

    def test_event_clock(self):
        self.assertFalse(b.phase_ok(10 * b.MS, 11))
        self.assertTrue(b.phase_ok(10 * b.MS + 1, 11))
        self.assertFalse(b.phase_ok(12 * b.MS, 11))
        self.assertEqual(
            b.restart(3, 100000, 1), (3 * b.WIRE + 200000, 3 * b.WIRE + 300000, 1)
        )
        self.assertEqual(
            b.restart(3, 100000, 2), (3 * b.WIRE + 100000, 3 * b.WIRE + 200000, 2)
        )
        self.assertEqual(b.place([30, 20], [20, 5, 30]), [3, 1])
        self.assertIsNone(b.place([30, 20], [19, 5, 40]))
        for key in [
            "single_held",
            "balanced_2",
            "balanced_4",
            "balanced_8",
            "groups15_5",
        ]:
            for expiry, row in self.m[key]["grid"].items():
                stats = row["scores"]
                self.assertEqual(sum(stats.values()), 2 * stats["examined"])
                self.assertEqual(bool(row["first_by_final_ms"]), expiry != "240")
