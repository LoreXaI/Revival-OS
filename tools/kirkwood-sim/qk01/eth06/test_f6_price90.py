# SPDX-License-Identifier: GPL-3.0-or-later
import unittest

from . import f6_price90 as price


class Price(unittest.TestCase):
    def test_strata(self):
        def row(p, missed=False):
            return dict(case=[[['svc', 'rx'], ['svc', 'tx']], 32, 0, p, 0, missed, 0, 18, True])
        design = [row('neutral', True)]+[row(p) for p in price.PRICES]+[row('benefit', True)]
        panels, extra = price.partition(design)
        self.assertEqual(len(panels), 1)
        self.assertEqual(set(panels[0].values()), set(range(2, 7)))
        self.assertEqual(extra, {'neutral_missed': [1], 'benefit_missed': [7]})
        with self.assertRaises(ValueError):
            price.partition(design+[row('neutral')])

    def test_transitions(self):
        counts = price.intersection([[], ['benefit'], ['adverse'], ['adverse', 'benefit']])
        self.assertEqual(counts['adverse>benefit'], dict(persisted=1, cleared=1, appeared=1))

    def test_service_vs_cpu_or_horizon(self):
        d = {1: [0]*8, 2: [1, 0, 0, 100000, 0, 0, 0, 0],
             3: [-1, 1000, 2500, 0, 0, 0, 0, 0]}
        out = price.losses(d, [1, 2, 3])
        self.assertEqual((out['loss'], out['tie'], out['cpu_gain_on_loss']), (2, 1, 1))
        self.assertEqual(out['service_loss_ge_ns'], [1, 0, 0, 0])
        self.assertEqual(out['service_loss_ns']['first_max_id'], 3)
        self.assertEqual(out['service_loss_ns']['median'], 2500)

    def test_provenance(self):
        with self.assertRaisesRegex(ValueError, 'drift'):
            price.reduce([{}]*364, [{}]*364)
