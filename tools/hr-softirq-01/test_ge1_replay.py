# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic GE1 negative controls. No paths to the private archive."""
import unittest
from hashlib import sha256

import ge1_replay as g


def fixture():
    samples = []
    for i in range(8):
        v = [i]*len(g.FIELDS)
        samples.append(dict(stage=g.STAGES[i//2], side=('before','after')[i%2],
                            bracket_cs=[1000*i,1000*i+2], values=v,
                            sha256=sha256(g.mib_bytes(v)).hexdigest()))
    rows = []
    for i in range(2):
        gaps = [500000]*4095
        for j in range(7,4095,8):
            gaps[j]=6500000
        gaps[2]=6000000
        times=dict(first=500000,gaps=gaps)
        counters=dict(majflt=0,reads=4096,shorts=0,first_ns=100000,
                      cpu_ns=1000000000,elapsed_ns=sum(gaps)+500000)
        frame=dict(bracket_cs=[[t+2000*i for t in (1870,1900)],[t+2000*i for t in (3050,3070)]],
                   cpu_ticks=[10]*10,ge1={k:1 for k in g.FIELDS[:8]},irq={'31':200})
        tx=dict(delta=dict(bytes_acked=2**28,data_segs_out=100,total_retrans=3,
                           bytes_retrans=12,dsack_dups=1,total_rto=0),drained=True,
                gauges=dict(unacked=[1,0],notsent_bytes=[0,0]))
        rows.append(dict(index=i,mode=('free','burst')[i],cap=128,full_match=True,
                         health_rc=i*64,readback=not i,drained=not i,rx=times,tx=times,
                         starts=[j*10000000 for j in range(512*i)],rx_counters=counters,
                         sender=tx,receiver=dict(delta=dict(bytes_received=2**28,data_segs_in=100)),
                         frame=frame,peer_tcp_ext={'TCPLossProbes':1}))
    return dict(schema='hr-ge1-ref-01-v1', fields=g.FIELDS, keeper=g.EVENTS.copy(),
                rows=rows,mib=samples,pins={'scope':'a'*64},restored=True)


class Evidence(unittest.TestCase):
    def setUp(self):
        self.data=fixture()
        self.second=self.data['rows'][1]

    def test_partial(self):
        report=g.report(self.data)
        self.assertEqual(len(report['windows']),7)
        a,b=report['doses']
        self.assertEqual((a['formal'],b['formal']),('admitted','excluded-post'))
        self.assertEqual(a['receiver']['all']['n'],4095)
        self.assertFalse(b['keeper_drained'])
        self.assertTrue(b['tcp_sender_drained'])
        self.assertEqual(b['receiver']['internal']['n'],3584)
        self.assertEqual(b['receiver']['boundary']['n'],511)
        self.assertEqual(b['receiver']['internal']['tails'][5]['n'],1)
        self.assertEqual(b['receiver']['boundary']['tails'][5]['n'],511)

    def test_no_promotion(self):
        for k,v in [('drained',True),('readback',True),('health_rc',0),('full_match',False)]:
            with self.subTest(k=k):
                self.second[k]=v
                self.assertRaises(ValueError,g.report,self.data)
                self.setUp()

    def test_incomplete(self):
        self.data['keeper'].remove('DRAINED')
        self.assertRaises(ValueError,g.report,self.data)

    def test_pacing(self):
        self.second['starts'][8]-=1
        self.assertRaises(ValueError,g.report,self.data)

    def test_not_drained(self):
        self.second['sender']['gauges']['notsent_bytes'][1]=1
        self.assertRaises(ValueError,g.report,self.data)

    def test_mib(self):
        for k,v in [('bracket_cs',[8,9]),('side','after'),('stage','restore.transition'),
                    ('sha256','a'*64)]:
            with self.subTest(k=k):
                self.data['mib'][4][k]=v
                self.assertRaises(ValueError,g.report,self.data)
                self.setUp()

    def test_discontinuity(self):
        s=self.data['mib'][5]
        s['values'][-1]=0
        s['sha256']=sha256(g.mib_bytes(s['values'])).hexdigest()
        self.assertRaises(ValueError,g.report,self.data)

    def test_bracketing(self):
        self.second['frame']['bracket_cs'][1]=[4690,4750]
        self.assertRaises(ValueError,g.report,self.data)

    def test_small_frame(self):
        self.second['frame']['ge1']['rx_errors']=0
        self.assertRaises(ValueError,g.report,self.data)


if __name__=='__main__':
    unittest.main()
