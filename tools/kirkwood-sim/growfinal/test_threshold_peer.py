# SPDX-License-Identifier: GPL-3.0-or-later
import unittest

from .threshold_peer import contrast, load, trial, summarize, onset


class Peer(unittest.TestCase):
    def test_reference(self):
        offsets = load('align-01','offsets',{})
        for p,q,case,us in ((1,0,'short',484000),(2,320,'short',480000),(1,0,'skew',12000)):
            i = offsets['shifts_us'][case].index(us)
            ref = offsets['groups'][f'{p}-{q}-{case}']['256']['points'][i]
            a,b = (trial(m,16384,64,p,q,case,us) for m in ['M16','G512'])
            self.assertEqual(contrast(a,b),ref)

    def test_early(self):
        for page,sign in ((32,1),(64,-1)):
            ref,late,early = [trial(m,k,page,2,320,'early',60000)
                              for m,k in [('G512',16384),('M16',16384),('M1',1024)]]
            self.assertEqual(ref[3],late[3])
            self.assertGreater(sign*(early[3]-ref[3]),20)
            d = summarize([early],[ref],[60000])
            self.assertEqual(d['slower'],int(sign>0))
            self.assertEqual(d['faster'],int(sign<0))
            self.assertIsNone(d['max_peer_gap_ms'])

    def test_observed_trigger(self):
        pair = onset(dict(G512=16384,M1=1024),32,2,320)['M1']
        self.assertLess(pair['start_us'],60000)
        self.assertEqual(pair['us'][0],pair['start_us']+1000)
        self.assertEqual(len(pair['us']),20)
        self.assertEqual(pair['rows']['M1'][0],
                         trial('M1',1024,32,2,320,'short',pair['us'][0]))

    def test_paced(self):
        archived = load('align-01','paired',{})['rows']['2-320-streaming']['rows']['256']
        r = trial('M16',16384,64,2,320,'streaming',0)
        self.assertEqual(r,[archived[0],*archived[1],archived[2][1],archived[4][1],sum(archived[7])])
