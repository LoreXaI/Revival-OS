# SPDX-License-Identifier: GPL-3.0-or-later
import unittest
from dataclasses import replace

from devices import mac, timed_mac
from qk01.eth06 import f6_napi as f6

from . import rings
from . import service as s


class Service(unittest.TestCase):
    def test_idle_cryptographic_engine_for_backup(self):
        peer = replace(s.BACK, phase_ms=50, port=1)
        alone = s.run([peer])["flows"][0]["first_data"]
        self.assertEqual(alone, s.run([s.DESK, peer])["flows"][1]["first_data"])

    def test_pressure_and_credit(self):
        a = s.run([s.STATION])
        self.assertEqual(a, s.run([s.STATION], 2, cap=0))
        self.assertEqual(s.run([s.MEDIA]), s.run([s.MEDIA], 4))
        b = s.run([s.STATION], 2)
        self.assertEqual(a["cpu_ns_MiB"], b["cpu_ns_MiB"])
        self.assertEqual(b["retained_B"], 0)
        self.assertEqual(b["peak_B"], 2 * s.MIB)
        self.assertGreater(b["full_MiB_s"], a["full_MiB_s"])
        self.assertEqual(b["flows"][0]["common"][-1], b["finish_ns"])
        self.assertRaises(ValueError, s.run, [replace(s.DESK, credit=0)])
        self.assertRaises(ValueError, s.run, [s.DESK], saving_ns_MiB=999999999)

    def test_transfer(self):
        d = s.accounting()["same"]
        item = d["cases"]["4000000"]
        self.assertEqual(item["deferred"]["cpu_ns_MiB"], d["reference"]["cpu_ns_MiB"])
        self.assertLess(
            item["deferred"]["full_MiB_s"], item["eliminated"]["full_MiB_s"]
        )

    def test_preserve_old_model(self):
        before = f6.trial("rx", "single", 64)
        self.assertEqual(before, rings.trial())
        self.assertEqual(before, rings.trial(ring=512))
        self.assertEqual(56, rings.trial(hold=4)["ports"][0]["drops"])
        self.assertTrue(rings.trial(hold=4, ring=256)["valid"])
        self.assertEqual(
            (mac.RX_SIZE, timed_mac.REFILL, f6.segmentation.STOP), (128, 64, 295)
        )
        self.assertNotIn("mem04", f6.POLICIES)
        self.assertEqual(before, f6.trial("rx", "single", 64))

    def test_overload(self):
        for ring in (128, 256, 512):
            self.assertEqual(0, rings.overload(ring, 46, 256)["dropped"])
            self.assertGreater(rings.overload(ring, 40, 256)["dropped"], 0)
