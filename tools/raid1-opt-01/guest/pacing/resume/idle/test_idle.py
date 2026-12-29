import unittest
from report import screen,inspect,retrospective

class Replay(unittest.TestCase):
    def test_duplicates(self):
        old = retrospective()
        self.assertEqual((old["counts"]["hits"],old["counts"]["distinct"],old["selected"]["n"]),(98,68,67))
        self.assertEqual(old["selected"]["sum_ns"],251638000)

    def test_orders(self):
        ok = dict(p95_ms=-6, reader_ms=4, raid_MiB_s=-4,busy=4)
        self.assertTrue(screen([ok,ok]))
        self.assertFalse(screen([ok]))
        for field,value in (("p95_ms",-4),("reader_ms",6),("raid_MiB_s",-6)):
            self.assertFalse(screen([ok,dict(ok,**{field:value})]))
        self.assertFalse(screen([dict(ok,busy=6)]*2))

    def test_balance(self):
        for signal in ([[1,61,0]],[[1,60,1]],[[1,60,1],[2,62,0],[3,61,0]],
                       [[1,60,1],[2,60,1]],[[1,52,128]]):
            with self.assertRaises((ValueError, AssertionError, RuntimeError)):
                inspect(dict(signal=signal),True)

if __name__=="__main__":
    unittest.main()
