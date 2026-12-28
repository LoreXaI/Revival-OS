# SPDX-License-Identifier: GPL-3.0-or-later
import unittest

from sim07 import network, score
from sim07c import ackclock, gro

from . import models, receiver, service, source
from .__main__ import dataset, read, report


class Transfer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.a = read("extract")
        cls.d = report(cls.a)

    def test_denominators(self):
        z = dataset()
        self.assertEqual(
            z["totals"],
            {"MiB": 422, "nas_retrans": 0, "pc_retrans": 5, "pc_repeat_B": 567},
        )
        self.assertEqual(z["veto"]["slot"], "a2")
        self.assertIsNone(self.d["smb"]["balanced"])
        self.assertFalse(z["fit_allowed"])
        self.assertFalse(self.d["profile_changed"])

    def test_clients(self):
        client = self.d["smb"]["client"]
        self.assertEqual(client["compatible"], 17)
        self.assertEqual(client["unique_positive"], 12)
        self.assertEqual(client["visible94"]["observed"], [113])
        for k, lengths in [
            ("b1", [113]),
            ("off-before", [88, 113]),
            ("off-after", [113, 140]),
        ]:
            self.assertEqual(client["rows"][k]["solutions"], [lengths])
            self.assertIsNone(client["rows"][k]["observed"])
        x = self.a["client"]["b1"]
        bad = dict(x, tcp=dict(x["tcp"], data_segs_out=100))
        self.assertEqual(service.candidates(bad)["solutions"], [])

    def test_irq(self):
        irq = self.d["irq"]
        self.assertEqual(irq["summary"]["historical_irq"]["within15"], 3)
        self.assertEqual(
            [irq["summary"][k]["within15"] for k in ("sim07", "f1", "swapped")],
            [2, 4, 0],
        )
        self.assertTrue(
            all(r["offset_error"] > 0 and r["reverse_error"] < 0 for r in irq["rows"])
        )
        self.assertGreater(irq["reverse_MAPE_pct"], irq["summary"]["f1"]["MAPE_pct"])

    def test_admission(self):
        for r in source("transfer")["cases"]:
            for charge, block in [
                (736, r["predicted_block_B"]),
                (768, r["guest_block_B"]),
            ]:
                self.assertEqual(
                    models.first(r["mss"], 65160, 65536, block, charge), r["payload_B"]
                )
                self.assertEqual(
                    models.first(r["mss"], 65160, 65536, block + 2, charge), 65536
                )
        with self.assertRaises(ValueError):
            models.first(1448, 65160, 65536, 48000, 700)

    def test_service(self):
        s = self.d["smb"]
        self.assertEqual(s["first_pair"]["earlier_of_49"], 38)
        self.assertEqual(s["first_pair"]["later_of_6"], 6)
        self.assertEqual(s["duration_delta_model_ns"], 46755000)
        self.assertEqual(s["stage_delta_ns"]["to_header"], 183854268)
        self.assertTrue(all(r["intervals_ok"] for r in s["rows"].values()))

    def test_frozen_intervals(self):
        old = network._read("live-92-v1/physical")["admitted"]
        for r, v in zip(old, score.compare(old)["windows"], strict=True):
            current = service.single(r, score.frozen("smb"))
            for k in ("duration_error", "interval_errors"):
                self.assertEqual(current[k], v[k])
            self.assertEqual(current["drift_error_ns"], v["delta_error_ns"])
        self.assertTrue(self.d["smb"]["sim07_rate_pass"])
        self.assertFalse(self.d["smb"]["phy01_rate_pass"])

    def test_receiver(self):
        r = self.d["receiver"]
        self.assertEqual(r["96"]["over32"], [3, 23])
        self.assertEqual(len(r["94"]["continuous"]), 48)
        x = r["96"]["continuous"][22]
        self.assertEqual(
            (x["delay_range_min_ns"], x["min_received_at_first"], x["first_ack"]),
            (706795, 59, [167101, 94120]),
        )
        for t, expected in [(gro.FRAME, 0), (1000, gro.FRAME - 1000)]:
            v = receiver.envelope([0, t], [(0, 1448), (1448, 2896)], [[-1, 0]])
            self.assertEqual(v["delay_range_min_ns"], expected)
        with self.assertRaises(ValueError):
            receiver.envelope([0, 1], [(0, 1448), (1449, 2897)], [[-1, 0]])

    def test_g13(self):
        for credit in (8, 16, 32, 64):
            for p in (0, 96000, 192000, 256000):
                old = ackclock.simulate(credit=credit, period=p)
                new = receiver.simulate(credit=credit, period_ns=p)
                for key in (
                    "groups",
                    "peak_used",
                    "acks",
                    "first_drop",
                    "completion_ns",
                ):
                    self.assertEqual(old[key], new[key])
        self.assertEqual(receiver.simulate(credit=96, hold_ns=960000)["first_drop"], 65)
        self.assertEqual(
            receiver.simulate(credit=96, hold_ns=960000, ring=128)["first_group"], 83
        )
