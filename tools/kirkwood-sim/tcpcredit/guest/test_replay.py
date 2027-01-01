"""Public evidence replay. No guest, privileged operations or network."""
from pathlib import Path
import json
import unittest
from .reduce import ORDER, compare, phase, stats


class Replay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root=Path(__file__).resolve().parents[4]
        cls.d=json.loads((root/'wiki/docs/testing/evidence/tcp-credit-01/v1/guest.json').read_bytes())

    def test_decision(self):
        for name,a,b in [('rx','rx1','rx2'),('hz100','tx0','tx3'),('hr','tx1','tx2')]:
            decision=compare(self.d[a],self.d[b])
            self.assertEqual(self.d['selection'][name],decision)
            self.assertFalse(any(x.get('passes') for x in decision.values() if isinstance(x,dict)))
            with self.assertRaises(ValueError):
                compare(self.d[b],self.d[a])

    def test_limits(self):
        self.assertEqual(stats([2001,2000])['excess'],1)
        w=phase([(1,0,0),(2,0,1),(2,3,2),(3,65536,3)],1,2)
        self.assertEqual((w['zero'],w['reopen'],w['at64']),(1,1,0))
        with self.assertRaises(ValueError):
            phase([],1,2)

    def test_receive(self):
        w=self.d['wire1']
        self.assertEqual([x['connection']['syn'] for x in w[:4]],[65160,11584,23168,46336])
        self.assertEqual([x['connection']['scale'] for x in w[4:9]],[1,2,2,3,4])
        for r in w[11:14]:
            self.assertGreater(r['announced']['zero'],0)
            self.assertGreater(r['announced']['reopen'],0)
            self.assertEqual(r['connection']['backward_B'],0)
            self.assertGreater(r['tail']['last_B'],65536)
        for r in w[12:14]:
            self.assertEqual(r['announced']['last_B'],65536)
        p=[r['during_pause'] for r in self.d['pause']]
        self.assertTrue(all(not v['adjust'] and v['span_us']>=100000 for v in p))
        self.assertEqual((p[1]['inner_cap'],p[2]['inner_cap']),(0,178))

    def test_pacing(self):
        for boot,res in [('tw0',10000000),('tw1',1)]:
            v=self.d[boot]
            self.assertEqual([x['initcwnd'] for x in v[:3]],[10,4,16])
            self.assertEqual(v[0]['resolution_ns'],res)
            for x in v[3:5]:
                self.assertEqual(x['status'],[1]*7)
            for x in v[5:7]:
                self.assertEqual(x['status'],[0]*3+[1]*4)
                self.assertEqual(x['released'],[0xffffffff,x['before'][0]])
                self.assertGreater(x['tail_counts']['arms'],0)
            self.assertEqual(v[-1]['status'],[0]*7)

    def test_coverage(self):
        for k in ORDER:
            self.assertIn(k+'/console',self.d['sha256'])
        for k in ['nf1','nf2','nf3','nf4']:
            self.assertEqual(self.d[k]['writes'],80)
            runs=self.d[k]['runs']
            self.assertEqual(sorted(r['mode'] for r in runs),[0,0,0,1,2])
            if 'connection' in self.d[k]:
                self.assertEqual(self.d[k]['connection']['backward_B'],0)
                for r in runs:
                    c=r['counters']
                    self.assertEqual(c['advanced_B'],c['marker_B']+c['msg_B'])
                    self.assertEqual(c['tcp_calls'],c['marker_calls']+c['msg_calls'])
                    self.assertEqual(c['peek'],0)
                    self.assertEqual(r['window']['last_B']==65536, bool(r['mode']))
