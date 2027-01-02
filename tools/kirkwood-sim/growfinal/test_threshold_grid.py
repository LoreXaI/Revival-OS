# SPDX-License-Identifier: GPL-3.0-or-later
import unittest

import numpy as np

from .threshold_grid import ENDS, LABELS, PAGES, SIZES, grid, pareto, prefixes, ties


class Grid(unittest.TestCase):
    def test_calendar(self):
        # Independent arithmetic count, including stop exactly at the marker.
        self.assertEqual(len(SIZES), 121)
        for t in (1024, 1920, 2048, 4096, 8192, 16384):
            for phase in PAGES:
                first = t+4*phase
                for tail in (128,256):
                    jobs, unused, used = prefixes(phase,t,tail,ENDS)
                    small = np.where(ENDS<=64,1,2+(ENDS-1)//128)
                    small = np.minimum(small,1+first//128)
                    large = np.where(ENDS<=first,0,1+(ENDS-first+tail-129)//512)
                    np.testing.assert_array_equal(jobs,small+large)
                    np.testing.assert_array_equal(unused,128*small+512*large-ENDS)
                    np.testing.assert_array_equal(used,np.maximum(0,ENDS-128*small))
                    self.assertEqual((unused[first//4-1],unused[first//4]),(128,636))

    def test_ties(self):
        x = np.array([[1,2],[2,1],[1,2],[2,2],[2,3]])
        self.assertEqual(pareto(x).tolist(), [True,True,True,False,False])
        self.assertEqual(ties(np.array([1.,2.,1.]), ['a','b','c']), ['a','c'])

    def test_distribution(self):
        r = grid()
        cases = r['cases']
        self.assertEqual(cases['20']['pareto_E'], ['M1'])
        self.assertEqual(cases['264']['pareto_E'], ['M1'])
        self.assertEqual(cases['inverse']['prices']['5.12']['best_five'],['M2'])
        self.assertEqual(cases['inverse']['prices']['5.12']['best_E'],['M1.875'])
        self.assertEqual(cases['all']['pareto_E'],list(LABELS[1:]))
        self.assertEqual(cases['preview']['half'][-1][:2],[0.65625,108])
        self.assertEqual(cases['264']['half'][-1][:2],[6.,0.])
        for m,j,c in [('G512',129,128),('M16',129,128),('M2',46,256),('M1',40,256)]:
            self.assertIn([16384,j,c],r['events'][m]['32'])
