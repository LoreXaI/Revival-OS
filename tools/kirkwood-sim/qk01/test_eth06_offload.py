# SPDX-License-Identifier: GPL-3.0-or-later
import json
import unittest

from eth06.offload import EVIDENCE, replay


class SegmentationScreen(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((EVIDENCE / "observations.json").read_bytes())
        self.rows = self.data["matched4"]["rows"]
        self.stop = self.data["free"]["rows"][1]

    def test_recorded(self):
        result = replay(self.data)
        self.assertEqual(result, json.loads((EVIDENCE / "replay.json").read_bytes()))
        matched = result["matched4"]
        self.assertAlmostEqual(matched["native_spread"]["nas_busy_ms_MiB"], 70/370)
        self.assertFalse(matched["comparable"])
        self.assertTrue(all(c["delta"] is None for c in matched["contrasts"]))
        self.assertEqual([m["balance"]["extra_frames"] for m in matched["rows"]],
                         [22528, 0, 22525, 0, 22526])
        self.assertEqual(result["free"]["stop_irq_s"], 12740)
        self.assertIsNone(result["free"]["contrast"])
        self.assertFalse(result["fit_allowed"])
        geometry = result["geometry"]
        self.assertEqual(geometry["model_frames_per_skb"]["driver32"], 23)
        for setting in ("tso-off", "both-off"):
            self.assertEqual(geometry["port_frames_per_tx_packet_range"][setting], [1, 1])

    def test_threshold(self):
        for row, active in zip(self.rows[::2], [285, 300, 315]):
            row["tx_ticks"] = [active, 0, 0, 800-active, 0, 0, 0, 0]
        self.assertTrue(replay(self.data)["matched4"]["comparable"])
        self.rows[0]["tx_ticks"][0] -= 1
        self.assertFalse(replay(self.data)["matched4"]["comparable"])

    def test_irq_elapsed(self):
        self.stop["irq_intervals_cs_count"][-1][0] = 250
        with self.assertRaisesRegex(ValueError, "IRQ stop"):
            replay(self.data)

    def test_interruption_scope(self):
        self.data["free"]["unstarted"].pop()
        with self.assertRaisesRegex(ValueError, "unstarted"):
            replay(self.data)

    def test_unconfirmed_return(self):
        self.stop["restore_verified"] = False
        with self.assertRaisesRegex(ValueError, "unconfirmed restore"):
            replay(self.data)

    def test_missing_bytes(self):
        self.rows[3]["received_B"] -= 1
        with self.assertRaisesRegex(ValueError, "delivery"):
            replay(self.data)

    def test_profile_order(self):
        self.rows[1]["profile"] = "both-off"
        with self.assertRaisesRegex(ValueError, "window order"):
            replay(self.data)
