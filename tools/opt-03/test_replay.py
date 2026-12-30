# SPDX-License-Identifier: GPL-2.0
import unittest

import family
from lcd_replay import aligned, idle_delta


class TestFamily(unittest.TestCase):
    def test_intersection(self):
        r = family.group([(1, 3), (6, 12)], [2, 8, 11], [(3, 10)], [(1, 7)])
        self.assertEqual((r['current_ns'], r['residual_ns'], r['rx_ready_ns'],
                          r['rx_ready_residual_ns']), (6, 4, 4, 3))

    def test_one_slow_gap(self):
        t = 10**6
        r = family.group([(1, t), (2*t, 5*t)], [0, 3*t, 5*t], [], [])
        self.assertEqual(r['slow_gaps'], 1)

    def test_spans(self):
        with self.assertRaises(ValueError):
            family.group([(1, 8), (6, 12)], [2, 8, 11], [], [])

    def test_parent(self):
        n = len(family.LABELS)
        self.assertEqual(n, 71)
        self.assertEqual(sorted(v for seq in family.REFERENCE.values() for v in seq), list(range(1, n)))

    def test_reuse(self):
        with self.assertRaises(ValueError):
            family.tree([(1, 1, 7, 3, [2]), (2, 1, 7, 3, [2])], 1)

    def test_missing_exit(self):
        with self.assertRaises(ValueError):
            family.tree([(5, 1, 7, 8, [3])], 1)

    def test_wrap(self):
        counter = dict(rx_errors=0, rx_discard=1, bad_frames_received=0)
        pair = [dict(counter, rx_bytes=2**32-80, good_octets_received=50, good_frames_received=1, rx_packets=2),
                dict(counter, rx_bytes=20, good_octets_received=150, good_frames_received=2, rx_packets=3)]
        data = dict(mac=pair, cpu=[dict(ge0_rx_bytes=x['rx_bytes']) for x in pair])
        self.assertEqual(aligned(data)['mac'][1]['rx_bytes'], 2**32+20)
        self.assertEqual(data['mac'][1]['rx_bytes'], 20)
        pair[1]['good_octets_received'] -= 1
        with self.assertRaises(ValueError):
            aligned(data)

    def test_idle(self):
        def sample(t, u):
            return dict(cs=[t, t+3], ticks_first=[u, 1, 2, 3, 4], ticks_last=[u, 1, 2, 3, 5],
                        context=[u, 1, 20], cpu=[10]*10)
        pair = [sample(1, 10), sample(801, 12)]
        self.assertEqual(idle_delta(pair)['total_ticks'], 2)
        with self.assertRaises(ValueError):
            idle_delta(pair[::-1])
        pair[0]['ticks_first'][0] += 1
        with self.assertRaises(ValueError):
            idle_delta(pair)


if __name__ == '__main__':
    unittest.main()
