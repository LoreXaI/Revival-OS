# SPDX-License-Identifier: GPL-3.0-or-later
import unittest

from sim09.readahead import stream
from .markers import MIB, low, route, summary


class MarkerTests(unittest.TestCase):
    def test_reference(self):
        for arm, step in (("REF", 32), ("GROW512", 128)):
            for cut in (4096, 4144, 4192, 4240, 264*MIB, 512*MIB):
                x = route(arm, cut)
                ref = stream(step, cut, 1024*MIB)
                for k in ("extra_kib", "first_page", "markers"):
                    self.assertEqual(x[k], ref[k])

    def test_thresholds(self):
        for arm in ("NATIVE512", "BOUNDED"):
            self.assertIsNone(route(arm, 4192)["first_page"])
            self.assertEqual(route(arm, 4193)["first_page"], 4192)
            self.assertEqual(route(arm, 4209, first=48)["first_page"], 4208)
            self.assertEqual(route(arm, 264*MIB)["step64_count"], 1)
        self.assertEqual(route("NATIVE512", 4240)["extra_kib"], 704)
        self.assertEqual(route("BOUNDED", 4240)["extra_kib"], 192)
        self.assertEqual(summary("NATIVE512")["sweep"]["steady"]["mean_kib"], 736)
        self.assertEqual(summary("BOUNDED")["sweep"]["steady"]["mean_kib"], 352)

    def test_phase_shift_changes_short_contrast(self):
        full, limited = (summary(m)["phase_sensitivity"] for m in ("NATIVE512","BOUNDED"))
        diff = lambda cut: [a["extra_kib"][cut]-b["extra_kib"][cut]
                            for a,b in zip(full, limited, strict=True)]
        self.assertIn(0, diff("16960"))
        self.assertEqual(diff("17408"), [512]*4)

    def test_contraction_preserves_tail(self):
        for arm, tail in (("NATIVE512", 128), ("BOUNDED", 32)):
            x = route(arm, 264*MIB, pressure=(48*MIB, 64*MIB))
            self.assertEqual(x["contraction"]["retained_pages"], tail)
            self.assertGreaterEqual(x["resumed_page"], 64*MIB + 130*32)

    def test_low(self):
        for ram in (160, 256, 512):
            fields = dict(total=ram*MIB, reserve=512, dirty=90, writeback=10)
            edge = ram*MIB//32 + 100
            self.assertFalse(low(free=768, inactive=edge-1, **fields))
            self.assertFalse(low(free=767, inactive=edge, **fields))
            self.assertTrue(low(free=767, inactive=edge-1, **fields))
