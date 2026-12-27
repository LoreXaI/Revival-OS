# SPDX-License-Identifier: GPL-3.0-or-later
import unittest

from . import f6_tails90 as t


class Tails(unittest.TestCase):
    def test_signed_and_relative(self):
        m = t.metric([-10, -20, 1, 0], [100, 400, 1000, 1])
        self.assertEqual(m['tie'], 1)
        self.assertEqual(m['gain']['ns']['median'], 15)
        self.assertEqual(m['gain']['ns']['first_max_id'], 2)
        self.assertEqual(m['gain']['pct']['first_max_id'], 1)
        self.assertEqual(m['gain']['pct']['median'], 7.5)
        self.assertEqual(m['loss']['ge_permille'], [1, 0])
        self.assertEqual(t.metric([0], [1])['loss']['ns'], None)
        with self.assertRaises(ValueError):
            t.metric([-1], [0])

    def test_nearest_rank(self):
        stats = t.distribution(list(enumerate(range(1, 21), 1)))
        self.assertEqual((stats['median'], stats['p95'], stats['maximum']), (10.5, 19, 20))

    def test_service_overlap_and_horizon(self):
        def row(delta):
            ref = [1000000]*8
            return dict(front=[], rows={'ref': dict(cost=ref),
                        'new': dict(cost=[a+b for a, b in zip(ref, delta, strict=True)])})
        stats, rows = t.compare([row([0, 0, 0, 100000, 0, 0, 0, 0]),
                                 row([-10000, -1000, 1000, 0, 1000, 0, 0, 0])], 'new', 'ref')
        self.assertEqual(stats['outcomes']['loss'], 2)
        self.assertEqual(stats['service_loss_ge_ns'], [1, 0, 0, 0])
        self.assertEqual(stats['service_gain_ge_ns'], [1, 0, 0, 0])
        self.assertEqual(stats['cpu_gain_ge_permille'], [1, 1])
        former = [[-x for x in r] for r in rows]
        shifts = t.sensitivity(former, rows)
        self.assertEqual(shifts['reversal_ids'], [1])
        self.assertEqual(shifts['metrics']['busy']['reversal_ids'], [2])
        self.assertEqual(shifts['metrics']['busy']['abs_shift_ns']['median'], 10000)

    def test_integrity(self):
        with self.assertRaisesRegex(ValueError, 'simultaneous'):
            t.reduce([], [])
        with self.assertRaisesRegex(ValueError, 'drift'):
            t.reduce([{}]*364, [{}]*364)
