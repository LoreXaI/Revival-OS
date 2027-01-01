# SPDX-License-Identifier: GPL-3.0-or-later
"""Only synthetic local flows. Frozen reference and protection are separate."""
import unittest
from .series import PRICES, METRICS, trial, score, controls
from .driver import run, FRAME, T0, MS, MSS
from .recovery import Gate, Load, Recovery, Receiver
from ..model.learning import trial as original


class Sensitivity(unittest.TestCase):
    def test_exact_baseline(self):
        for p in (0,193):
            c=Load('overload',block_us=1800,phase_us=p)
            for name,cap in [('ref',0),('ideal',128)]:
                ref=original(c,'rx','shared','steady',(cap,0),PRICES)
                row=run(c,name,PRICES,20,[])
                for k in METRICS+['cpu_ns']:
                    self.assertEqual(row[k],ref[k])

    def test_separate_guards(self):
        ref=dict.fromkeys(METRICS,20*FRAME)
        candidate=dict(ref, drops=0,rx_p99_ns=17*FRAME,sensitive_max_ns=22*FRAME)
        self.assertTrue(score(ref,candidate)['win'])
        self.assertFalse(score(ref,candidate)['pareto'])
        self.assertTrue(score(ref,dict(candidate,sensitive_max_ns=22*FRAME+1))['veto'])
        self.assertFalse(score(ref,dict(ref,drops=0))['win'])
        self.assertFalse(score(ref,ref)['pareto'])

    def test_feedback(self):
        rows={c.name:run(c,'ref',PRICES,'rack',[]) for c in controls()}
        self.assertEqual(rows['group']['wire']['rack'],4)
        self.assertEqual(rows['one_hole']['duplicates'],0)
        self.assertEqual(rows['reorder_short']['wire']['retrans'],0)
        self.assertEqual(rows['reorder_long']['drops'],0)
        self.assertGreater(rows['reorder_long']['duplicates'],0)
        self.assertEqual(rows['tail']['wire']['tlp_repeat'],1)
        self.assertEqual(rows['one_tail']['wire']['rto'],1)
        self.assertGreater(rows['probe_lost']['wire']['rto'],0)
        self.assertEqual(rows['late_ack']['duplicates'],1)
        self.assertEqual(rows['late_ack']['drops'],0)
        self.assertEqual(rows['reader']['drops'],0)

    def test_probe_spends_only_authorized_credit(self):
        for allowed,kind in [(2,'tlp_repeat'),(3,'tlp_new')]:
            r=Recovery(120,10000,True)
            r.sent(0,0,MSS,'original')
            r.sent(FRAME,MSS,MSS,'original')
            self.assertIsNone(r.next_packet(r.pto-1,allowed*MSS,4*MSS))
            self.assertEqual(r.next_packet(r.pto,allowed*MSS,4*MSS)[1],kind)

    def test_no_future_information(self):
        cold=trial(Load('quiet'),'rack')
        hot=trial(Load('pressure',block_us=1800),'rack')
        self.assertEqual(cold['ref']['pre'],hot['gate']['pre'])
        self.assertIsNone(cold['gate']['diverge_ns'])
        r=hot['gate']
        self.assertLess(r['loss_ns'],r['gate_ns'])
        self.assertLess(r['gate_ns'],r['times'][0]['accepted'])
        self.assertLessEqual(r['times'][0]['accepted'],r['diverge_ns'])

    def test_suppressed_window_update(self):
        r=trial(Load('cleanup',block_us=1500,phase_us=193),20)['gate']
        self.assertNotIn('offer',r['times'][0])
        self.assertLess(r['times'][0]['withheld'],r['diverge_ns'])

    def test_expiry(self):
        gate=Gate()
        gate.update(T0,False)
        self.assertEqual(gate.until,0)
        gate.update(T0,True)
        gate.update(T0+MS,True)
        self.assertEqual((gate.hits,gate.until,gate.elapsed),(2,T0+17*MS,17*MS))

    def test_capacity_before_cleanup(self):
        f=Receiver(Load('small',capacity_kib=128),'ref',Gate(),0,'rack')
        f.read=f.next=128*1024
        f.limit=f.next+70*1024
        f.next+=16*1024
        self.assertTrue(f.consume(2*MS,16*1024))
        self.assertLessEqual(max(f.choice),128*1024)
        self.assertEqual(f.cnt['growth'],0)
        self.assertEqual(f.space,128*1024)

    def test_ack_spacing(self):
        for gap in (0,4):
            c=Load('spacing',block_us=1800,ack_hold_us=12000,gap_slots=gap)
            r=trial(c,'rack')
            self.assertTrue(all(x['completed']==[x['rx_ns']] for x in r.values()))
            self.assertGreaterEqual(r['gate']['times'][0]['accepted'],T0+12*MS)
