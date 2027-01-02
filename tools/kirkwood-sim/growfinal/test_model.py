# SPDX-License-Identifier: GPL-3.0-or-later
import unittest

from .model import report


class GrowModel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = report()

    def test_reference(self):
        ref = self.data['original']
        self.assertEqual((ref['n'], ref['losses_gt_001'], ref['gains_gt_001']), (4096, 0, 3876))
        self.assertEqual(ref['delta_128_MiBs'][2], 6.4549)
        self.assertEqual(ref['median_jobs'], 627)
        stops = self.data['concurrency']['cuts']
        self.assertAlmostEqual(stops['E256']['mean_KiB'] - stops['G512']['mean_KiB'], 126.502)
        self.assertEqual(stops['G512']['cuts'], stops['E256']['cuts'])

    def test_factorial(self):
        self.assertEqual(self.data['first_64KiB'], dict(reference=[262, 262], ordered=[260, 260],
                                                      swap=[420, 264], two_swaps=[420, 268]))
        for key, trial in self.data['factorial']['data'].items():
            g, r, e, er = trial['rows']
            if key.startswith(('ordered-', 'reference-')):
                self.assertEqual((g, e), (r, er))
            self.assertEqual(g[5], e[5])
            self.assertEqual(r[5], er[5])
            self.assertEqual((g[-1], e[-1]), (r[-1], er[-1]))
            self.assertAlmostEqual(trial['effects'][-1], er[0]-e[0]-r[0]+g[0], delta=.0003)
        example = self.data['factorial']['data']['swap-128-2-50']['rows']
        self.assertEqual([r[5] for r in example], [686, 628, 686, 628])
        self.assertLess(example[3][0], example[2][0])
        self.assertGreater(example[3][6], example[2][6])

    def test_second(self):
        q = self.data['concurrency']
        self.assertEqual(q['offsets']['2-320-short']['losses'], 13)
        self.assertEqual(q['offsets']['1-0-short']['delta_first_ms'][-1], 92.0897)
        skew = q['points']['1-0-skew-12000']['reference']
        self.assertEqual(skew[0][0], skew[2][0])
        # Moving the first issue alone can reverse the effect on the short reader.
        p = q['points']['2-320-short-480000']
        self.assertGreater(p['reference'][2][2][1], p['reference'][0][2][1])
        self.assertLess(p['ordered'][2][2][1], p['ordered'][0][2][1])
