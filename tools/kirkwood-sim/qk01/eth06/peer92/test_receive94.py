# SPDX-License-Identifier: GPL-3.0-or-later
import unittest

from .receive94 import intervals, view, MIB
from ..f6_smb.extras94 import contrast


def pkt(t,k,seq,ack,n,flags=16):
    return dict(ns=t,kind=k,seq=seq,ack=ack,length=n,opts='',flags=flags,win=64,gso=1)


class Receiver(unittest.TestCase):
    def setUp(self):
        self.size=MIB+136
        self.lane=dict(frames=[[0,'transform',MIB+80,31,37]],total_B=self.size)
        self.row=dict(peak_reads=1,delivery_ns=[30],submit_ns=[1])
        self.data=[pkt(1,2,100,0,0,2),pkt(2,1,200,101,0,18),pkt(3,2,101,201,0),
                   pkt(32,1,201,101,100),pkt(34,1,401,101,self.size-200),
                   pkt(36,1,301,101,100),pkt(37,1,301,101,100),pkt(39,2,101,201+self.size,0)]
    def test_incomplete(self):
        self.lane['total_B']-=4
        with self.assertRaises(ValueError):
            intervals(self.lane)
    def test_hole_and_repeat(self):
        r=view(self.data,self.lane,30,self.row)
        self.assertEqual(r['overlap_B'],100)
        self.assertEqual(r['gaps_ns']['maximum'],2)
        self.assertEqual(r['delivery'][0]['overlaps'],1)
        self.assertEqual(r['delivery'][0]['last_to_sink_ns'],23)
    def test_confounded(self):
        self.row['peak_reads']=2
        with self.assertRaises(ValueError):
            view(self.data,self.lane,30,self.row)
    def test_controls(self):
        a=dict(cap_B=MIB,peak_reads=1,trace_sha256='a',first_ns=100,max_between_ns=100,
               worker=dict(worker_ms=5),MiB_s=11,tcp=dict(nas=dict(total_retrans=3)))
        with self.assertRaises(ValueError):
            contrast(a,a)
        b=dict(a,trace_sha256='b',MiB_s=12)
        self.assertEqual(contrast(a,b)['MiB_s'],-1)
        with self.assertRaises(ValueError):
            contrast(a,dict(b,cap_B=8*MIB))

    def test_fill_with_out_of_order_tail_and_repeat(self):
        from .receive94 import holes
        events=[dict(seq=a,end=b,ns=t) for t,(a,b) in enumerate(
            [(0,2),(6,9),(4,6),(4,6),(2,3),(3,4)])]
        result,=holes(events,10)
        self.assertEqual((result['size_B'],result['first_fill_ns'],result['complete_ns']),(4,1,4))
        with self.assertRaises(ValueError):
            holes(events[:-1],10)
