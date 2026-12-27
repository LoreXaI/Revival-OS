# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic timing and hash-bound post-hoc diagnostics, without network I/O."""
import json
import unittest

from . import f6_ack as f


class Ack(unittest.TestCase):
    def test_rounding_and_last_packet(self):
        self.assertEqual(f.probe(125, 1000, 2, 0), 3*f.MS)
        self.assertEqual(f.probe(125, 250, 2, 1), 3*f.MS)
        self.assertEqual(f.probe(125, 250, 1, 0), 200*f.MS)
        self.assertRaises(ValueError, f.probe, 125, 250, 0, 0)
        self.assertRaises(ValueError, f.probe, 125, 250, 2, 4)

    def test_same_applied_ack_and_distinct_causes(self):
        paths = [(4*f.MS, 0, f.MS), (0, 4*f.MS, f.MS), (0, 0, 5*f.MS)]
        for path, before, after in zip(paths, ['repeat_before_driver']*2 + ['repeat_after_driver'],
                    ['repeat_before_driver', 'ack_first', 'repeat_after_driver'], strict=True):
            self.assertEqual(f.race(3*f.MS, *path), before)
            self.assertEqual(f.race(3*f.MS, *path, quick=True), after)
        self.assertEqual(f.race(5100000, *paths[0]), 'tie')
        self.assertEqual(f.race(f.PERIOD, *paths[0]), 'outside_burst')

    def test_buffer_can_hide_a_stall(self):
        small, large = [f.tx_pause(1, n, 200, 0) for n in (1, 16)]
        self.assertEqual(small['delivery_lag_ns'], large['delivery_lag_ns'])
        self.assertGreater(small['max_lag_ns'], 100*f.MS)
        self.assertEqual(large['max_lag_ns'], 0)
        self.assertEqual(large['max_pending_B'], 13*65536)
        self.assertEqual(f.tx_pause(2, 4, 200, 0, shared=True)['max_lag_ns'], 200*f.MS)
        self.assertEqual(f.tx_pause(2, 1, 0, 0)['delivery_lag_ns'], f.MS)
        self.assertRaises(ValueError, f.tx_pause, 1, 0, 0, 0)

    def test_replay_and_design(self):
        result = f.run()
        self.assertEqual(result, json.loads(json.dumps(f.run(), allow_nan=False)))
        self.assertFalse(result['fit_allowed'] or result['promotion'])
        rows = result['ack']['rows']
        self.assertEqual(sum(r['scenarios'] for r in rows), 864)
        for r in rows:
            self.assertEqual(sum(r['reference'].values()), r['scenarios'])
            self.assertLessEqual(r['avoided_with_ideal_early_ack'].keys(), {'ack_deferral'})
        self.assertTrue(any(0 < r['marker_visible_phases'] < 16 for r in result['tx']['rows']))
        hist = result['historical']
        self.assertEqual(hist['rx']['repeat_before_driver_ack_ns'], 45105)
        self.assertIsNone(hist['rx']['peer_expiry_ns'])
        self.assertEqual(hist['guest_repeated_cases_out_of_two']['65536'],
                         dict(native=0, hold=2, loss=2))
        self.assertEqual(set(hist['tx_excluded']), {'4', '15'})
