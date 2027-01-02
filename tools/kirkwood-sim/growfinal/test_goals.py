# SPDX-License-Identifier: GPL-3.0-or-later
import unittest

import numpy as np

from .goals import comparison, early_stops, stop_rows, load


class Goals(unittest.TestCase):
    def test_strata(self):
        ref = np.array([[10., 20.], [10., 15.], [20., 25.]])
        alt = np.array([[13., 21.], [9., 16.], [17., 21.]])
        r = comparison(ref, alt, ['a', 'b', 'c'])
        self.assertEqual(r['fixed']['low']['min']['delta'][0], -1)
        self.assertEqual(r['fixed']['low']['max']['delta'][-1], 3)
        self.assertEqual(r['reselected']['gap']['below'], 2)
        self.assertEqual(r['narrowed_without_loss'], 0)

    def test_stops(self):
        result = stop_rows(load('align-01', 'paired', {}))
        self.assertEqual(result['E256']['more'], 190)
        self.assertEqual(result['E384']['more'], 380)
        self.assertEqual(result['W256']['more'], 0)
        self.assertEqual(result['E256']['mean_delta_KiB'], 126.502)

    def test_marks(self):
        p = early_stops()['phases_pages']
        def at(page, mode, end):
            return next((jobs, extra) for stop, jobs, extra in p[str(page)][mode]['at_stop'] if stop == end)

        self.assertEqual(at(32, 'NATIVE-G512', 128), (2, 128))
        self.assertEqual(at(32, 'NATIVE-G512', 132), (3, 636))
        self.assertEqual(at(32, 'G512', 132), (3, 252))
        self.assertEqual(at(64, 'G512', 264*1024), (627, 384))
        self.assertEqual(at(64, 'E256', 264*1024), (627, 384))
        for page in p:
            for m in ['G512', 'E256']:
                delayed = at(page, m, 264*1024)
                early = at(page, 'NATIVE-'+m, 264*1024)
                self.assertEqual(delayed[0]-early[0], 96)
                self.assertEqual(delayed[1], early[1])
