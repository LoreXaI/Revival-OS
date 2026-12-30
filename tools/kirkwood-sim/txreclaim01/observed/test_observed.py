# SPDX-License-Identifier: GPL-2.0
"""Regressioni sul replay pubblico da clone locale con gli oggetti dei due rami."""
from pathlib import Path
import importlib.util
import unittest

spec = importlib.util.spec_from_file_location('tx_observed', Path(__file__).with_name('reduce.py'))
reduce = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reduce)


class Observed(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = reduce.build()

    def test_hist(self):
        for bad in ([0]*9, [0]*7, [1]*7+[-1], [1]*7+[True]):
            with self.assertRaises(ValueError):
                reduce.hist(bad)
        self.assertEqual(reduce.hist([0,1,2,3,4,5,6,7])['R_without_T'], 9)

    def test_ge0(self):
        g = self.data['ge0_diag']
        self.assertTrue(g['diagnostic_only'])
        self.assertEqual(g['causes']['irq']['exclusive'],[0,3,0,349,602,0,0,17])
        self.assertEqual(g['causes']['poll']['exclusive'],[0,0,3,37,86,0,0,2])
        self.assertEqual(g['kick_ns_inclusive'], 230925)
        self.assertEqual(g['kicks']['pointer_equal'],408)
        r = g['profiles']['rx_only']
        self.assertEqual((r['polls'],r['polls_with_reclaim'],r['polls_finding_tx'],
                          r['tx_reclaimed'],r['reclaimed_without_new_cause']), (557,36,36,37,0))
        self.assertEqual(sum(p['tx_reclaimed'] for p in g['profiles'].values()),482)
        self.assertEqual(g['profiles']['uncertain']['tx_reclaimed'],53)

    def test_t0(self):
        tx = self.data['t0_85']['02']
        self.assertEqual(tx['causes']['IRQ']['exclusive'],[0,474,721,279,2036,51,14,0])
        self.assertEqual(tx['causes']['NAPI']['E'],257)
        self.assertEqual((tx['bank']['tx_desc'],tx['bank']['ie_normal']), (48080,1302))
        rx = [self.data['t0_85'][i]['causes']['IRQ'] for i in ('06','07','11')]
        self.assertEqual(sum(r['exclusive'][1] for r in rx),19)
        self.assertEqual(sum(r['collections'] for r in rx),9641)

    def test_ge1(self):
        g = self.data['ge1_ref']
        self.assertFalse(g['s9'])
        self.assertEqual(sum(r['retrans'] for r in g['rows']),279)
        self.assertTrue(all(r['retrans']==r['dsack'] and not r['segment_gap'] for r in g['rows']))
        self.assertEqual([r['p99_ns'] for r in g['rows'] if r['cap']==256 and r['mode']=='burst'],
                         [10939715,11119585])


if __name__ == '__main__':
    unittest.main()
