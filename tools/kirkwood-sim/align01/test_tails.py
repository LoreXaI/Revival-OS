# SPDX-License-Identifier: GPL-3.0-or-later
import unittest
from .tails import p99, residual, contrast

class Residuals(unittest.TestCase):
    def test_rank(self):
        for n in (263,262,261,248):
            self.assertEqual(p99(range(n,0,-1)),n-2)

    def test_sign(self):
        self.assertEqual(residual(1,4,3)['signed_pct'],[-75,-25])
        self.assertEqual(residual(2,1,3)['nearest_ms'],1)
        self.assertEqual(residual(2,3,4)['nearest_ms'],0)

    def test_partial_order(self):
        for b,y,expected in [([1,2],5,'same_input'),([2,4],5,'unresolved'),
                             ([3,4],2,'opposite'),([3,5],5,'match')]:
            self.assertEqual(contrast([1,2],b,3,y)['verdict'],expected)
