# SPDX-License-Identifier: GPL-3.0-or-later
import unittest
from .report import reduce, LAYOUT
from .budget import capacity, scenarios


def synthetic():
    for p in range(4):
        for j in range(8):
            i = 7-j if p%2 else j
            for t in range(5):
                k = (i+2*(p//2)+(4-t if p%2 else t))%5
                ns = (100,70,50,60,55)[k]*100000
                yield [p,i,*LAYOUT[i],k,ns,ns,0,0,0,1]


class Validation(unittest.TestCase):
    def test_bill(self):
        rows=scenarios()
        self.assertEqual(len(rows),30)
        case=rows[20]
        self.assertAlmostEqual(case['released_core_pp'],8.893,places=3)
        self.assertAlmostEqual(case['cpu_ceiling_MiB_s'],39.982,places=3)
        for args in [(25,1,1),(25,.1,41),(0,0,0)]:
            with self.assertRaises(ValueError):
                capacity(*args)

    def test_pairs(self):
        rows=list(synthetic())
        result=reduce(rows)
        self.assertEqual(result["disturbances"],[0,0,0,160])
        self.assertTrue(result["times"]["cpu"]["bitmap_primary"])
        self.assertEqual(result["times"]["cpu"]["beats_bitmap"],[2])
        rows[0][6]*=2
        self.assertEqual(reduce(rows)["suspect_cpu"],[0])

    def test_veto(self):
        rows=list(synthetic())
        for data in (rows[:-1],rows[::-1],rows[:1]*160):
            with self.assertRaises(ValueError):
                reduce(data)
        rows[120][8]=1
        with self.assertRaises(ValueError):
            reduce(rows)
