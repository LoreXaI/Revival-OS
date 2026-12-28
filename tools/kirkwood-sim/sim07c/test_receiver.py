# SPDX-License-Identifier: GPL-3.0-or-later
import json
import unittest

from sim07b.tcp import rx_event

from .receiver import race, report


class ReceiverTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = report()

    def test_archive(self):
        self.assertEqual(self.d, json.loads(json.dumps(self.d, allow_nan=False)))
        p = self.d["physical"]
        for name, expected in [
            ("83", (22, 24)),
            ("84-paced", (2, 5)),
            ("84-free", (82, 81)),
            ("84a-solo", (28, 53)),
            ("84a-dual", (313, 303)),
            ("94-off", (51, 48)),
            ("94-path", (2, 5)),
        ]:
            for i, n in enumerate(expected):
                self.assertEqual(p[f"{name}/ge{i}/tx"]["retrans"], 0)
                rx = p[f"{name}/ge{i}/rx"]
                self.assertEqual((rx["retrans"], rx["dsack"], rx["rto"]), (n, n, 0))
        self.assertEqual(p["94-cost/ge1/rx"]["retrans"], 148)
        self.assertEqual(p["94-off/ge1/rx"]["MiB"], 160)
        self.assertEqual(p["94-off/ge0/rx"]["MiB"], 160)
        self.assertEqual(self.d["local189"]["copy_to_ack_ns"], 45105)
        self.assertEqual(self.d["local189"]["both_ge_189"], 3)

    def test_guest(self):
        for origin in ("ARM", "Ryzen"):
            cases = self.d["guest"]["prefix5792_without_hold"]
            self.assertLess(
                cases[origin + "/now"]["median_ns"],
                cases[origin + "/deferred"]["median_ns"],
            )
        controls = self.d["controls"]
        self.assertEqual(
            controls["early_injected"],
            {"copy_first": 4, "ack_first": 2, "dsack_first": 4, "old_sent": 6},
        )
        self.assertEqual(len(controls["bridge64"]), 6)
        for c in controls["bridge64"]:
            if c["mode"] == "native":
                self.assertFalse(c["repeated"])
                continue
            self.assertEqual(c["drop"], int(c["mode"] == "loss"))
            self.assertEqual(c["dsack"], int(c["mode"] == "hold"))
            self.assertEqual(c["repeated"][0]["repeated_B"], 376)

    def test_same_arrival_order_different_mechanisms(self):
        self.assertEqual(race(reader=4080)["first_path"], "natural")
        self.assertEqual(race(reader=4100)["first_path"], "tie")
        self.assertEqual(race(reader=6000)["first_path"], "copy")
        self.assertEqual(
            race(reader=4100)["first_ack_us"], race(reader=6000)["first_ack_us"]
        )
        for kwargs in (
            {"gro": 4200},
            {"release": 4300},
            {"backlog": 4150},
            {"reverse": 4100},
        ):
            self.assertTrue(race(reader=0, **kwargs)["repeat_before_next_write"])

    def test_rearm(self):
        self.assertFalse(race(reader=6000, partial=100)["repeat_before_next_write"])
        self.assertTrue(race(reader=6000, partial=3900)["repeat_before_next_write"])
        self.assertFalse(race(reader=0, partial=500)["rearmed"])
        self.assertFalse(race(reader=45000, partial=100)["covered_before_next_write"])
        for lag in (0, 1000, 2500, 3000, 3500, 4000, 8000):
            self.assertEqual(
                race(reader=950 + lag)["repeat_before_next_write"],
                rx_event(lag)["repeat"],
            )
        with self.assertRaises(ValueError):
            race(reader=3750)
        with self.assertRaises(ValueError):
            race(reader=-1)
