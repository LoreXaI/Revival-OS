import unittest
from .rx import ledger


class Ledger(unittest.TestCase):
    def test_guest(self):
        for h in (112,128):
            for n in (0,4032,4096):
                d = ledger(16777253,n,h)
                self.assertEqual((8193,4097,4097-n,16777253-n*4096),
                                 tuple(d[k] for k in ('ref_spans','align_spans','page_spans','residual_B')))
    def test_limits(self):
        for args in [(37,1,128),(4096,-1,112),(4096,0,512),(4095,0,112)]:
            with self.assertRaises(ValueError):
                ledger(*args)
