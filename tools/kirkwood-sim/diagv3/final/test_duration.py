from copy import deepcopy
import unittest
from .duration import MIB, sidecar


def sample():
    start=[3,3,0,0,0,0,0,0]
    end=[3,3,1586,202,266288,133,0,0]
    off=[3,0,*end[2:]]
    log=''.join(' '.join(map(str,[name,stamp,*words]))+'\n'
                for name,stamp,words in zip(('before','active','end','off','reopen'),
                    (1,2,6,7,8),([3,0,*start[2:]],start,end,off,off)))
    return dict(keeper_log=log,profile='single',isolated=True,nfsd_delta_B=264*MIB,
                edges=[[3,112*MIB,[3,3,324,192,266288,3,0,0]],
                       [4,120*MIB,[3,3,360,202,266288,7,0,0]]])


class Duration(unittest.TestCase):
    def test_tail(self):
        r=sidecar(sample())
        self.assertEqual((r['trailing_without_grants_B'],r['trailing_without_grants_ns']),(144*MIB,2))

    def test_resume(self):
        s=sample()
        s['edges'][1][2][3]=192
        self.assertEqual(sidecar(s)['trailing_without_grants_B'],0)

    def test_invalid(self):
        s=sample()
        for change in (dict(edges=[]),dict(isolated=False),dict(profile='tandem'),dict(nfsd_delta_B=230*MIB)):
            with self.assertRaises(ValueError):
                sidecar(dict(s,**change))
        for index,value in ((0,3),(1,100*MIB),(2,[3,3,360,202,266289,7,0,0]),
                            (2,[3,3,360,190,266288,7,0,0]),(2,[3,3,360,202,266288,7,0,1])):
            altered=deepcopy(s)
            altered['edges'][1][index]=value
            with self.assertRaises(ValueError):
                sidecar(altered)
