# SPDX-License-Identifier: GPL-3.0-or-later
from unittest import TestCase

from devices.edma import Controller, Violation
from devices.edma_probe import simulate


class EdmaProbe(TestCase):
    def test_stops(self):
        for bus in ("soc","pcie"):
            a, b = [simulate(bus, 8, 9, flag, 300, 10) for flag in (False, True)]
            self.assertEqual(a["commands"], b["commands"])
            self.assertEqual((a["stops"],b["stops"]), (7,15))
            self.assertEqual(b["wait_irq_off_us"], 4650)
            self.assertEqual(a["wire_bytes_per_pause_1gbe"], 38750)
            self.assertLess(a["added_us"],b["added_us"])
            self.assertGreater(a["adjacent_us"][-1],b["adjacent_us"][-1])
            self.assertEqual(a["global_us"][:2], [8000,8000])

    def test_idle_and_drain(self):
        c = Controller("soc")
        c.ports[0].mode = "idle"
        for _ in range(8):
            c.admin(0,"smart")
            c.finish_admin(0)
        self.assertEqual(c.stops,0)
        c.issue(0,0)
        with self.assertRaises(Violation):
            c.admin(0,"smart")
