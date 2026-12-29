import unittest
from analyze import reduce_cell, DOSE

class Writer(unittest.TestCase):
    def row(self):
        d = [0]*17
        d[2] = DOSE+8192
        d[6] = 16384
        return dict(kind=3,post=19,jobs=[dict(duration_ns=64,intervals_ns=[1]*64)]*2,
                    disks=[d,d],counts=[10,4,5,1],wall_ns=100,busy=4)

    def test_denominators(self):
        r=reduce_cell(self.row())
        self.assertEqual(r["with_fsync_ms"],8/1e6)
        self.assertEqual(r["without_fsync_ms"],56/1e6)
        self.assertEqual(r["common_max_ms"],1/1e6)
        self.assertEqual(r["useful"]/r["bundle"],100/64)

    def test_rejections(self):
        for bad in (dict(counts=[10,7,5,1]),dict(wall_ns=63),dict(disks=[[0]*17]*2)):
            with self.assertRaises(ValueError):
                reduce_cell(dict(self.row(),**bad))

if __name__=="__main__":
    unittest.main()
