# SPDX-License-Identifier: GPL-3.0-or-later
import hashlib
import unittest
from .decode import PACKET,TIMER,decode,witness,timeline
from .history import contrast,reduce


class Peer(unittest.TestCase):
    def test_strict_metadata(self):
        data=PACKET.pack(10,110,220,0,320,0,1,16,0,0,bytes(40))
        c=dict(lost=0,bad=0,other=0,nonlinear=0,fragment=0,seen=1,rx=1,tx=0,timer=0)
        end=dict(client_port=12,tuple_bound=True,reason='stop',bytes=96,drop_count=0,
                 invalid=0,monotonic_ns=20,counters=c,sha256=hashlib.sha256(data).hexdigest())
        m=dict(stopped=end,ready=dict(monotonic_ns=1,record_size=96))
        p,t=decode(data,m,12)
        self.assertEqual(p[0]['ack'],220)
        self.assertFalse(t)
        for key in ('lost','nonlinear','fragment','bad','other'):
            c[key]=1
            with self.assertRaises((ValueError,AssertionError,RuntimeError)):
                decode(data,m,12)
            c[key]=0

    def test_witness(self):
        a,b=dict(kind=1,ns=15,seq=3,gso=0),dict(kind=2,ns=31,seq=5,gso=0)
        self.assertEqual(witness([a,b],[dict(a,ns=10),dict(b,ns=40)])['tx']['count'],1)
        with self.assertRaises((ValueError,AssertionError,RuntimeError)):
            witness([a,b],[dict(a,seq=4),b])

    def test_timer(self):
        from .decode import FIELDS
        x=dict(zip(FIELDS,TIMER.unpack(bytes(96))),now=8,expires=12,nxt=65536,una=5792,ns=55)
        sequence=[dict(x,kind=3,pending=5),dict(x,kind=4,bits=2,pending=5),dict(x,kind=5),
                  dict(x,kind=7,seq=65160,endseq=65536),dict(x,kind=6)]
        rows=timeline(sequence,10,0)
        self.assertTrue(rows[1]['rearm'])
        self.assertFalse(rows[1]['deadline_changed'])
        self.assertEqual(rows[1]['expiry_delta_ticks'],4)
        self.assertEqual(rows[2]['retransmit_B'],376)
        self.assertEqual(rows[2]['new_B'],0)
        sequence[3]['err']=-1
        self.assertEqual(timeline(sequence,10,0)[2]['retransmit_B'],0)
        rows=timeline([dict(x,kind=5),dict(x,kind=6,nxt=66560)],10,0)
        self.assertEqual(rows[0]['new_B'],1024)

    def test_evidence(self):
        rows=[dict(stratum='1',pins={'get.csv':str(i)},rate=i+1,
                   retrans_B_per_MiB=0,max_gap_ms=3,between_ms=2) for i in range(5)]
        self.assertIsNone(contrast(rows)['rate']['pearson'])
        self.assertEqual(reduce(rows)['gets'],5)
        with self.assertRaises((ValueError,AssertionError,RuntimeError)):
            reduce(rows+rows[:1])

    def test_application_clock_and_joint_ranges(self):
        from .replay import flow,join_ranges
        def p(kind,ns,seq,ack,flags,n=0):
            return dict(kind=kind,ns=ns,seq=seq,ack=ack,length=n,opts='',flags=flags,win=10)
        packets=[p(2,1,1,0,2),p(1,2,91,2,18),p(2,3,2,92,16,5),
                 p(2,4,9,92,16,3),p(2,8,7,92,16,2),p(2,10,7,92,16,2)]
        a,_=flow(packets,[6])
        self.assertEqual(a['events'][-2]['all_gaps_closed_ns'],4)
        self.assertEqual(a['events'][-2]['delivered_before'],1)
        self.assertEqual(list(join_ranges(a,[(5,7)])),[[(3,5,7),(4,5,7)]])
