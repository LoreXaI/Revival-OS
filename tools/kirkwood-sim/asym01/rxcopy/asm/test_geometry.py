# SPDX-License-Identifier: GPL-2.0-only
import unittest
import geometry as g


class Geometry(unittest.TestCase):
    def test_fragmentation(self):
        for size in (1,37,1316,1317,3968,3969,4096,4097,65536,262144,524288):
            for phase in (0,1,132,1444,1447):
                body,file=g.split(size,phase)
                for parts,start,n,slot in ((body,phase+4,128+size+(-size)%4,1448),
                                           (file,128,size,4096)):
                    done=0
                    for src,dst,length in parts:
                        self.assertEqual(done,dst)
                        self.assertEqual(length,min(n-done,slot-(start+done)%slot,4096-done%4096))
                        done+=length
                    self.assertEqual(done,n)

    def test_shift(self):
        for kib,calls in ((64,993),(256,985),(512,983)):
            count=1024//kib+1
            r=g.model(kib,dict(excess_B=132*count+3,sent_B=132*count+3+g.SIZE))
            self.assertEqual((r['body']['calls'],r['file']['calls']),(calls,513))
            for stage in ('body','file'):
                for col in ('src','dst','length'):
                    for histogram in r[stage][col].values():
                        self.assertEqual(sum(histogram.values()),r[stage]['calls'])

    def test_reject(self):
        with self.assertRaises(ValueError):
            g.model(64,dict(excess_B=0))


if __name__=='__main__':
    unittest.main()
