# SPDX-License-Identifier: GPL-3.0-or-later
import unittest
from .reduce93 import compare, mib, summarize
from .replay import flow


class Reverse(unittest.TestCase):
    def test_shell_headers_and_missing(self):
        edge={'net/snmp':'echo\nTcp: RetransSegs\nTcp: 1',
              'net/netstat':'shell-prompt\nTcpExt: TCPFastRetrans\nTcpExt: 0'}
        self.assertEqual(mib(edge),{'RetransSegs':1,'TCPFastRetrans':0})
        edge['net/netstat']+=' 4'
        with self.assertRaises(ValueError):
            mib(edge)

    def test_tap_direction_order_and_payload(self):
        a=dict(kind=1,seq=200,ack=1,length=1448,opts='',flags=16,win=2)
        b=dict(a,seq=1648,length=376)
        c=dict(a,kind=2,seq=1,ack=1648,length=0)
        self.assertTrue(compare([a,b,c],[c,a,b])['rx']['same_order'])
        self.assertFalse(compare([a,b,c],[c,b,a])['rx']['same_order'])
        self.assertEqual(compare([a,b,c],[a,c])['rx']['bpf_only'],1)
        self.assertEqual(compare([a,b,c],[a,b,dict(c,win=0)])['tx']['tap_only'],1)

    def test_queued_data_with_hole_and_repeat(self):
        def pkt(ns,side,seq,ack,n,flags=16):
            return dict(ns=ns,kind=side,seq=seq,ack=ack,length=n,opts='',flags=flags,win=100)
        events=[pkt(0,2,100,0,0,2),pkt(1,1,200,101,0,18),pkt(2,2,101,201,0),
                pkt(3,1,205,101,4),pkt(5,1,201,101,4),pkt(7,1,205,101,4)]
        _,server=flow(events,[6],block=None)
        self.assertEqual(server['events'][-2]['all_gaps_closed_ns'],2)
        self.assertEqual(server['events'][-1]['delivered_before'],1)
        self.assertEqual(server['repeated_B'],4)
        self.assertEqual(server['unique_B'],8)
        self.assertFalse(server['open_gap'])
        self.assertIsNone(summarize([]))

    def test_dsack_exact_and_direction(self):
        from .reduce93 import repetitions
        a=dict(ns=1,seq=0,end=169,payload_B=169,repeated_B=0)
        tx=dict(events=[a,dict(a,ns=15,repeated_B=169,already_acked=False)])
        ret=dict(events=[dict(ns=17,dsack=True,sack=[[0,169]])])
        row,=repetitions(tx,ret,-10)
        self.assertEqual((row['since_first_ns'],row['to_dsack_ns'],row['get_relative_ns']),(14,2,5))
        ret['events'][0]['sack']=[[1,169]]
        self.assertIsNone(repetitions(tx,ret,-10)[0]['to_dsack_ns'])
