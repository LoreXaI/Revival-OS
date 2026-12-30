import unittest
from pauses import analyse,contrast,MS

class Blocks(unittest.TestCase):
    def test_strict(self):
        g=[MS,2*MS,4*MS,8*MS,16*MS,32*MS,32*MS+1]+[0]*4088
        a=analyse(g,1,1448)
        s=a['groups']['all']
        self.assertEqual(a['blocks_per_alignment'],181)
        self.assertEqual([x['count'] for x in s['thresholds'].values()],[6,5,4,3,2,1])
        self.assertEqual(s['thresholds']['32']['excess_ns'],1)
        self.assertEqual(s['thresholds']['2']['sum_ns'],92*MS+1)
        self.assertEqual(s['intervals'][0],[4,3*MS+1,7*MS+1])
        self.assertEqual(sum(s['per_16MiB']),5)
    def test_phase_and_pacing(self):
        p=analyse([10*MS if i%8==1 else 0 for i in range(2,4097)],33,None,True)
        a=p['groups']
        self.assertEqual(a['inside']['thresholds']['2']['count'],0)
        self.assertEqual(a['boundary']['observations'],511)
        self.assertEqual(a['all']['phases']['10'],[1,1])
        self.assertEqual(a['all']['start_near_tick'],510)
        self.assertIsNone(a['inside']['phases']['10'][0])
    def test_closure(self):
        fast=analyse([MS]*4095,4*MS)
        slow=analyse([MS]*4094+[8*MS],2*MS)
        out=contrast(fast,slow)
        for t in out['thresholds'].values():
            self.assertEqual(t['excess_delta_ns']+t['capped_delta_ns'],5*MS)
        self.assertEqual(out['thresholds']['2']['share_pct'],120)
        self.assertIsNone(contrast(fast,fast)['thresholds']['2']['share_pct'])
        for bad in ([MS]*4094,[0]*4094+[-1],[True]*4095):
            with self.assertRaises(ValueError):
                analyse(bad,0)
