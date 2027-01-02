# SPDX-License-Identifier: GPL-3.0-or-later
import unittest

from .threshold_md import MODES, historical, pair, single


class NativeMD(unittest.TestCase):
    def test_baselines(self):
        rows = historical({})
        self.assertEqual(len(rows),11)
        self.assertEqual(rows['single-0']['MiB_s'],60.337)
        self.assertEqual(rows['dual-512-0-0']['useful_ms'],2640)
        self.assertEqual(rows['dual-512-0-12']['jumps'],[135,0])
        self.assertEqual(rows['dual-0-320-0']['both'],152.501)

    def test_affinity(self):
        for mode,kib in MODES.items():
            n = 627 - 6*(16-kib//1024)
            self.assertEqual(single(mode,64,256)['commands'],[n,0])
            r = pair(mode,64,2,320,0,'skew')
            self.assertEqual(r['commands'],[[n,0],[0,n]])
            self.assertEqual(r['jumps'],[0,0])
            self.assertGreater(r['pending_ms'],r['useful_ms'])
            self.assertGreater(r['useful_ms'],1800)

    def test_both_on_one(self):
        r = pair('M1',64,1,0,12000,'skew')
        self.assertEqual(r['switches'],[0,0])
        self.assertEqual(r['jumps'],[1063,0])
        self.assertEqual(r['useful_ms'],0)

    def test_short(self):
        a,b = [pair('M1',p,2,320,60000,'short') for p in (32,64)]
        self.assertEqual(a['commands'][1],[4,5])
        self.assertEqual(b['commands'][1],[0,9])
        self.assertEqual(a['switches'],[0,1])
        self.assertGreater(a['pending_ms'],b['pending_ms'])
        self.assertLess(a['useful_ms'],b['useful_ms'])
