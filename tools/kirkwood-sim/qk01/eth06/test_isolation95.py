# SPDX-License-Identifier: GPL-3.0-or-later
import unittest

from . import isolation95 as iso


class Isolation(unittest.TestCase):
    def setUp(self):
        self.spec = iso.plan()[5]
        self.frames = [dict.fromkeys(iso.KEYS, 0) for _ in range(6)]
        self.times = [3_100_000_000, 4_000_000_000, 9_000_000_000, 9_900_000_000]

    def measure(self, left=3_000_000_000, right=10_000_000_000):
        return iso.check(self.spec, self.times, left, right, self.frames)

    def test_outer_rx(self):
        for i in (2, 3, 4, 5):
            self.frames[i].update(rx_packets=1, rx_bytes=337)
        self.frames[5].update(rx_packets=2, rx_bytes=674)
        v = self.measure()
        self.assertEqual([x['rx_bytes'] for x in v['intervals']], [0, 337, 0, 0, 337])
        self.frames[2].update(rx_packets=0, rx_bytes=0)
        with self.assertRaisesRegex(ValueError, 'measurement'):
            self.measure()

    def test_faults_anywhere(self):
        for key in ('rx_errors', 'tx_errors', 'rx_dropped', 'tx_dropped', 'tx_bytes', 'tx_packets'):
            self.frames[-1][key] = 1
            with self.assertRaisesRegex(ValueError, 'custody'):
                self.measure()
            self.frames[-1][key] = 0
        self.frames[0]['multicast'] = 1
        with self.assertRaisesRegex(ValueError, 'custody'):
            self.measure()

    def test_both_margins_and_readers(self):
        for args in [(3_000_000_001,), (3_000_000_000, 9_999_999_999)]:
            with self.assertRaisesRegex(ValueError, 'margins'):
                self.measure(*args)
        self.times[0] = 2_999_999_999
        with self.assertRaisesRegex(ValueError, 'margins'):
            self.measure()

    def test_missing_and_out_of_scope(self):
        for i in (0, 4, 8, 11):
            self.spec = iso.plan()[i]
            with self.assertRaisesRegex(ValueError, 'scope'):
                self.measure()
        self.spec = iso.plan()[7]
        self.frames[1].pop('rx_packets')
        with self.assertRaisesRegex(ValueError, 'incomplete'):
            self.measure()
