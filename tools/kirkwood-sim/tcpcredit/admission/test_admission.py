# SPDX-License-Identifier: GPL-3.0-or-later
"""Unit, counterexample and differential checks for the admission driver."""
from copy import deepcopy
from dataclasses import replace
import unittest
from .lab import Case
from .__main__ import judge, pair, record, FRAME, T0


class Admission(unittest.TestCase):
    def setUp(self):
        self.c=Case('stress',block_us=1800)

    def test_reference_equivalence(self):
        # record checks every historical field on the old slot loop as well.
        for delay,expected in [('rack',35),(20,72)]:
            for mode in ('ref','gate','ideal'):
                r=record(self.c,mode,delay,[])
                if mode=='ref':
                    self.assertEqual(r['drops'],expected)

    def test_pulse_is_not_a_pause(self):
        c=replace(self.c,service='pause',block_us=10000)
        a,b=[record(replace(c,stall_us=t),'ref','rack',[]) for t in (0,1800)]
        self.assertEqual(a['debt']['bg_ns'],0)
        self.assertEqual(a['drops'],0)
        self.assertGreater(a['pause_drained'],0)
        self.assertGreater(b['drops'],0)
        self.assertGreater(b['pause_drained'],0)

    def test_credit_must_reach_peer(self):
        rows=pair(replace(self.c,ack_hold_us=12000))
        self.assertEqual((rows['ref']['first'],rows['ref']['later']),(35,35))
        r=rows['0']
        self.assertEqual((r['first'],r['later']),(35,0))
        self.assertLess(r['loss_ns'],r['times'][0]['offer'])
        self.assertLessEqual(r['times'][0]['accepted'],r['send_ns'])
        self.assertEqual(r['arrival_ns']-r['send_ns'],r['transit_ns'])
        self.assertGreater(r['flying'],0)

    def test_no_hidden_debt(self):
        r=pair(replace(self.c,service='normal'),local=True)
        for key,x in r.items():
            bg=x['background']
            self.assertEqual(bg['used_ns'],9000000)
            self.assertEqual(bg['release_ns'],r['ref']['background']['release_ns'])
            self.assertEqual(len(bg['end']),5)
            self.assertLessEqual(bg['end'][-1],x['horizon_ns'])
            self.assertEqual(x['debt']['future_queries'],11)
            self.assertGreater(x['query_end_ns'],T0)
        self.assertEqual(r['split5']['background']['overhead_ns'],150000)
        self.assertEqual(r['defer0'],r['always0'])

    def test_no_free_benefit(self):
        r=pair(replace(self.c,service='normal',block_us=0),local=True)
        self.assertFalse(any(x.get('service',{}).get('win') for x in r.values()))
        self.assertTrue(all(x['background']['decisions']==0 for x in r.values()))

    def test_individual_bound(self):
        a=record(replace(self.c,flows=2),'ref','rack',[])
        b=deepcopy(a)
        b['sensitive_p99_ns']-=3*FRAME
        self.assertTrue(judge(a,b)['win'])
        b['per_reader_ns'][0][0]+=3*FRAME
        self.assertTrue(judge(a,b)['veto'])
        b['per_reader_ns'][0][0]-=3*FRAME
        b['query_end_ns']+=3*FRAME
        self.assertTrue(judge(a,b)['veto'])
