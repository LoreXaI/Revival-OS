# SPDX-License-Identifier: GPL-3.0-or-later
"""Deterministic controls without a guest or network."""
import unittest
from .loop import Case, Flow, K, MSS, MS, T0, T1, WRITE, opening, run
from .__main__ import REF, costs


class TestLoop(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cost = costs()[0]

    def test_opening(self):
        self.assertEqual(opening(REF,10), (65160,7,10*MSS))
        for n in (8,16,32):
            self.assertEqual(opening(('I',n),10),(n*MSS,7,min(10,n)*MSS))
        self.assertEqual([opening(('W',n),10)[1] for n in (64,128,192,256,512)], [1,2,2,3,4])
        c = Case('warm',dose=WRITE,queries=False)
        self.assertEqual(run(c, REF,self.cost)['done_ns'],run(c,('I',8),self.cost)['done_ns'])

    def test_past_credit_and_zero(self):
        for kind in ('C1','C2'):
            f = Flow(Case('test'), (kind,64), 8*WRITE, 0)
            f.latched = True
            before = f.limit
            edge0 = f.ack(T0)[1]
            self.assertTrue(before <= edge0 < before+f.step)
            # Exact byte boundary (including short final bytes) at paused receiver.
            f.next = f.sent = edge0
            seq,edge,_changed,_ = f.ack(T0+MS)
            self.assertEqual(seq,edge)
            self.assertTrue(f.consume(T0+2*MS, WRITE))
            self.assertGreater(f.ack(T0+2*MS)[1],edge)
            self.assertEqual((f.cnt['zero'],f.cnt['reopen']), (1,1))
            self.assertTrue(f.consume(T1,2*WRITE))
            self.assertGreater(f.ack(T1)[1]-seq,64*K)

    def test_coupled(self):
        c = Case('pause',pause_ms=12)
        a,b = [run(c,(k,64),self.cost)['flow'][0] for k in ('C1','C2')]
        self.assertGreaterEqual(a['decision_ns'],12*MS)
        self.assertLess(b['effect_ns'],12*MS)
        self.assertGreater(a['first_native_ack_arrival_ns'],T1)
        self.assertGreater(b['first_native_ack_arrival_ns'],T1)
        self.assertNotEqual(a['completion_ns'],b['completion_ns'])

    def test_repair(self):
        c = Case('group', holes=4, reordered=True)
        r = run(c,REF,self.cost)
        self.assertEqual(r['drops'],4)
        self.assertEqual(r['flow'][0]['repairs'],4)

    def test_ineligible(self):
        c = Case('excluded',target=False)
        self.assertEqual(run(c,REF,self.cost),run(c,('C2',64),self.cost))
        c = Case('expired',pause_ms=12,stale=True)
        self.assertIsNone(run(c,('C1',64),self.cost)['flow'][0]['effect_ns'])


class Training(unittest.TestCase):
    def test_selects_separable_policy(self):
        from .learning import predict, train
        rows = [dict(x=[[x,0,0],[x,1,1]],scores=[0,1 if x >= 64 else -100])
                for x in (4,63,64,100)]
        tree = train(rows)
        self.assertEqual(tree['fixed'],0)
        self.assertEqual(tree['threshold'],63)
        self.assertEqual([predict(tree,[x,0,0]) for x in (0,63,64,65535)], [0,0,1,1])
        rows[1]['x'][1][0] = 65
        self.assertEqual(train(rows)['leaves'], [0])

    def test_release(self):
        from .learning import trial
        prices = costs()[0]
        c = Case('transfer')
        ref = trial(c,'tx','HZ100','steady',(0,0),prices)
        hr = trial(c,'tx','HR','steady',(0,96),prices)
        tick = trial(c,'tx','HZ100','steady',(0,96),prices)
        self.assertEqual(hr['x'],ref['x'])
        self.assertEqual(hr['x'],tick['x'])
        self.assertFalse(ref['pacing_assumed_retained'])
        self.assertEqual(hr['rounding_ns'],0)
        self.assertGreater(tick['rounding_ns'],0)
        self.assertGreater(hr['post_release_pacing_sites'],0)
        self.assertGreater(tick['post_release_pacing_sites'],0)
        self.assertGreater(tick['tx_ns'],hr['tx_ns'])

    def test_duplex(self):
        from .learning import trial
        prices = costs()[0]
        c = Case('held',flows=2,delay_us=300,ack_hold_us=2200,read_extra=5000,block_us=460)
        ref = trial(c,'both','HR','steady',(0,0),prices)
        action = trial(c,'both','HR','steady',(64,96),prices)
        self.assertEqual(ref['x'],action['x'])
        self.assertGreater(action['tx_ns'],action['tx_first_mib_ns'])
        self.assertGreater(action['rx_ns'],action['rx_first_mib_ns'])
