# SPDX-License-Identifier: GPL-3.0-or-later
import unittest

from .services import MIB, phase


class Phases(unittest.TestCase):
    def test_wire_speed(self):
        p = phase([i*8*MIB for i in range(1,265)])
        self.assertEqual(p['min_already_received_mib_at_first_mark_of_each_8'],0)
        self.assertEqual(p['marks_at_least_350ms'], [])

    def test_pair(self):
        t = 0
        stamps = []
        for i in range(264):
            t += (500 if i % 16 == 0 else 75 if i % 8 == 0 else 1)*1_000_000
            stamps.append(t)
        p = phase(stamps)
        self.assertEqual(p['marks_at_least_350ms'], list(range(1,265,16)))
        self.assertEqual(p['ninth_in_16']['n'],16)
        self.assertEqual(p['other']['n'],231)
        self.assertEqual(p['min_already_received_mib_at_first_mark_of_each_8'],6.165)

    def test_bad_trace(self):
        for v in ([1]*264, list(range(1,17))):
            with self.assertRaises(ValueError):
                phase(v)
