# SPDX-License-Identifier: GPL-3.0-or-later
import unittest
from .windows import banks, envelope, estimate, segment, EDGES, MIB, SIZE


class Capture(unittest.TestCase):
    def test_limit(self):
        self.assertIsNone(banks(65537,1,1))
        self.assertIsNone(banks(1,262145,2))
        self.assertIsNone(banks(1,524289,1))
        self.assertEqual(banks(32768,262144,2)['bytes'], int(27.5*MIB))
        self.assertEqual(banks(65536,524288,1)['events_per_port'],524288)

    def test_rounding(self):
        self.assertEqual(envelope(4,SIZE),5)
        self.assertEqual(envelope(4,SIZE+1),7)
        with self.assertRaises(ValueError):
            estimate(b'{}')

    def test_end(self):
        with self.assertRaises(ValueError):
            segment(EDGES[-1],EDGES[-1],1)
        w=segment(EDGES[-1]+MIB,EDGES[-1],1)
        self.assertEqual(w['after_B'],MIB)
        self.assertTrue(w['clipped'])

    def test_grid(self):
        w=segment(8<<30,EDGES[0],1)
        self.assertEqual(w['before_B']+w['after_B'],24*MIB)
        for k in ('before_B','after_B'):
            self.assertGreaterEqual(w[k],8*MIB)
