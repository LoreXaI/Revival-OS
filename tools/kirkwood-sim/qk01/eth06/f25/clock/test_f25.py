# SPDX-License-Identifier: GPL-3.0-or-later
"""All clocks, packets, ports and capture buffers are synthetic."""

from random import Random
import unittest
if __package__:
    from . import sync,decode,example,qk_consumer
else:
    import sync,decode,example,qk_consumer

row,meta=example.row,example.meta
M=1<<32
SYNC=example.SYNC
RAW=b''.join(example.LOCAL)

def params(**k):
    return dict(example.POLICY,local_complete=True,common_basis=True)|k

def ev(i,t,seq=0,n=1448,ack=0,**kw):
    return dict(id=i,ns=t,error_ns=0,kind='tx' if n else 'rx',
                seq=seq,end=(seq+n)%M,ack=ack,gso_segs=1)|kw

def compare(left,right,**k):
    return sync.associate(SYNC,left,right,**params(**k))['driver']

class TestClock(unittest.TestCase):
    def test_exact(self):
        c=sync.Clock(SYNC,0,0)
        self.assertEqual(c.to_local(120),[210,230])
        self.assertEqual(c.to_external(220),[110,130])
        self.assertEqual(c.to_local(120,4),[206,234])
        self.assertIsNone(c.to_local(20,1))
        self.assertIsNone(c.to_external(110))
        self.assertEqual(sync.Clock(SYNC,0,3).to_external(220),[107,133])

    def test_asymmetry_and_scale(self):
        c=sync.Clock([[0,109,109,10],[1000,1110,1110,1010]],1000,0)
        for t in (31,49,298,701,976):
            a,b=c.to_local(t)
            # True L(E) = 100 + E*1.001, not the midpoint of the exchange.
            self.assertLessEqual(a*1000,100000+t*1001)
            self.assertGreaterEqual(b*1000,100000+t*1001)
            x,y=c.to_external(t+100,1)
            self.assertTrue(x<=t<=y)

    def test_incompatible(self):
        for bad in [[],SYNC[:1],SYNC[::-1],[SYNC[0],[1000,1400,1400,1020]],
                    [[0,0,100,1],SYNC[1]],[[0,False,110,20],SYNC[1]]]:
            with self.assertRaises(ValueError):sync.Clock(bad,0,0)
        with self.assertRaises(ValueError):sync.Clock(SYNC,1000000,0)

class TestPair(unittest.TestCase):
    def test_bidirectional_and_stack(self):
        for receiver in (True,False):
            x=example.demo(receiver)
            self.assertEqual(x['qk']['delay_bounds_ns'],[[10,30],[10,30]])
            self.assertIsNone(x['without_clock']['delay_bounds_ns'])
            self.assertIsNone(x['qk']['association']['recovery_cause'])
        s=example.demo()['qk']['association']['stack_returns']
        self.assertEqual(len(s),1)
        self.assertEqual(s[0]['error'],-11)
        self.assertIsNone(s[0]['driver_id'])
        self.assertIsNone(s[0]['wire_id'])

    def test_offsets_wrap(self):
        local=[ev(1,200,M-40,72)]
        self.assertEqual(compare(local,[ev(2,120,M-40,72)])[0]['status'],'unique')
        self.assertEqual(compare(local,[ev(2,120,M-40,72,ack=1)])[0]['status'],'unmatched')

    def test_unknown(self):
        for kw in [dict(wire_complete=False),dict(common_basis=False),dict(local_complete=False)]:
            x=compare([ev(1,200)],[ev(1,120)],**kw)[0]
            self.assertEqual(x['status'],'unidentifiable')
            self.assertIsNone(x['delay_ns'])
        for right in ([ev(1,2)], [ev(1,120,ack=None)], [ev(1,120,gso_segs=0)]):
            self.assertEqual(compare([ev(1,200)],right)[0]['status'],'unidentifiable')

    def test_missing_late_and_uncertain(self):
        a=[ev(1,200)]
        self.assertEqual(compare(a,[])[0]['status'],'unmatched')
        self.assertEqual(compare(a,[ev(1,89)])[0]['status'],'unmatched')
        self.assertEqual(compare(a,[ev(1,89,error_ns=1)])[0]['delay_ns'],[0,0])
        self.assertEqual(compare(a,[ev(1,120)],tx_path_ns=[15,25])[0]['delay_ns'],[15,25])

    def test_repeated_attempts(self):
        sends=[ev(1,200),ev(2,400)]
        seen=[ev(1,120),ev(2,320)]
        self.assertEqual([x['status'] for x in compare(sends,seen)],['ambiguous']*2)
        self.assertEqual([x['wire_id'] for x in compare(sends,seen,tx_path_ns=[0,80])],[1,2])
        self.assertEqual(compare(sends,seen[1:])[0]['status'],'ambiguous')

    def test_ack_sack(self):
        a=[ev(1,300,n=0,ack=55)]
        b=[ev(1,180,n=0,ack=55,sack=[]),ev(2,185,n=0,ack=55,sack=[[30,55]])]
        self.assertEqual(compare(a,b)[0]['status'],'ambiguous')
        self.assertFalse(compare(a,b[:1])[0]['sack_compared'])
        a[0]['sack']=[]
        self.assertEqual(compare(a,b)[0]['wire_id'],1)

    def test_segmentation(self):
        a=[ev(1,200,n=2000,gso_segs=2)]
        b=[ev(1,125),ev(2,126,1448,552)]
        self.assertEqual(compare(a,b)[0]['status'],'unidentifiable')
        a[0]['segments_B']=[1448,552]
        self.assertEqual([x['wire_id'] for x in compare(a,b)],[1,2])
        a[0]['segments_B']=[1448,551]
        with self.assertRaises(ValueError):compare(a,b)

    def test_index_against_exhaustive(self):
        rng=Random(31728)
        for receiver in (True,False):
            for _ in range(10):
                a,b=[],[]
                for rows,origin in ((a,200),(b,100)):
                    for i in range(35):
                        rows.append(ev(i,origin+i,ack=rng.randrange(3),error_ns=rng.randrange(3),
                            kind='rx' if receiver else 'tx',sack=rng.choice([None,[],[[1,2]]])))
                p=[2,5]
                expected=[]
                clock=sync.Clock(SYNC,0,0)
                for l in a:
                    expected.append([w['id'] for w in b if w['ack']==l['ack']
                        and (None in (l['sack'],w['sack']) or l['sack']==w['sack'])
                        and sync._delay(l,clock.to_local(w['ns'],w['error_ns']),p) is not None])
                for z,ids in zip(compare(a,b,tx_path_ns=p,receiver=receiver),expected,strict=True):
                    self.assertEqual(z['candidates'],len(ids))
                    unique=len(ids)==1 and sum(ids[0] in r for r in expected)==1
                    self.assertEqual(z['wire_id'],ids[0] if unique else None)

    def test_proxy_basis(self):
        arg=dict(example.POLICY,local_side=0,receiver=False,local_complete=True,error_ns=0)
        for e,o in [(False,[0,0]),(True,None)]:
            x=qk_consumer.consume(example.fixture(),[],SYNC,end_to_end=e,origins=o,**arg)
            self.assertIsNone(x['delay_bounds_ns'])

class TestBinary(unittest.TestCase):
    def test_frozen(self):
        line=b'f25-v1 0 4096 7 7 0 0 0 0 1 64\n'
        r=decode.decode(RAW,decode.header(line))
        self.assertEqual(r['retransmit_pairs'],[[5,6]])
        self.assertEqual(r['events'][6]['error'],-11)
        self.assertEqual(r['events'][3]['begin_id'],2)
        self.assertEqual(r['anchor_id'],0)
        self.assertEqual(r['stop_mode'],'manual_before_tail')
        for s in (line[:-1],line+line,line.replace(b'1 64',b'0 64'),line.replace(b'4096',b'0088')):
            with self.assertRaises(ValueError):decode.header(s)

    def test_caps_and_global_trigger(self):
        for c in decode.CAPACITIES:
            d=decode.decode(b'',meta(0,capacity=c,trigger=True,port=1))
            self.assertEqual(d['stop_mode'],'unknown_at_tail_zero')
        self.assertEqual(decode.ROW.size,32)

    def test_truncation(self):
        for b in (RAW[:-1],RAW+b'!',RAW[32:]):
            with self.assertRaises(ValueError):decode.decode(b,meta(trigger=True))
        for kw in [dict(errors=1),dict(trigger=1),dict(capacity=512),dict(saved=6),
                   dict(lost=2),dict(port=True),dict(seen=8),dict(tail_remaining=65)]:
            with self.assertRaises(ValueError):decode.decode(RAW,meta(**kw))

    def test_invalid_records(self):
        for i,b in [(0,row(280,5,flags=16)),(0,row(200,5,flags=18)),
            (0,row(200,5,seq=1,flags=16)),(1,row(270,1,0,1,ack=1)),
            (1,row(270,1,0,2)),(3,row(300,4,1,1,flags=16,segments=2)),
            (3,row(300,8,1,1)),(5,row(330,6,1,1,length=1448)),
            (6,row(340,7,1,1,length=1449,segments=1))]:
            rows=example.LOCAL.copy()
            rows[i]=b
            with self.assertRaises(ValueError):decode.decode(b''.join(rows),meta(trigger=True))
        with self.assertRaises(ValueError):decode.decode(RAW,meta())
        with self.assertRaises(ValueError):
            decode.decode(RAW+row(400,1,1,2),meta(8,trigger=True,tail_remaining=64))

    def test_incomplete_streams(self):
        for unanchored in [0,1]:
            records=example.LOCAL[:-2]
            d=decode.decode(b''.join(records),meta(5,unanchored=unanchored,trigger=True,tail_remaining=2))
            self.assertEqual(decode.export(d,receiver=False,error_ns=0)['local_complete'],
                             not bool(unanchored))
        with self.assertRaises(ValueError):
            decode.decode(RAW,meta(trigger=True,tail_remaining=65))

    def test_linear_and_circular(self):
        for circular in (True,False):
            data=b''.join(row(i,1,0,i+1+int(circular)) for i in range(4096))
            d=decode.decode(data,meta(4096,seen=4097,lost=1,circular=circular))
            self.assertFalse(decode.export(d,receiver=False,error_ns=1)['local_complete'])
            self.assertEqual(d['edges']['lost_before'],int(circular))
            self.assertEqual(d['edges']['lost_after'],int(not circular))

    def test_window_edges(self):
        stream=[row(10,4,flags=16,segments=1),row(10,3),
                row(20,2,1),row(20,6,1,length=100,segments=1)]
        d=decode.decode(b''.join(stream),meta(4))
        self.assertEqual(d['edges']['rx_without_begin'],1)
        self.assertEqual(d['edges']['poll_end_without_begin'],1)
        self.assertEqual(d['edges']['open_poll'],2)
        self.assertEqual(d['edges']['open_attempt'],3)
        self.assertFalse(decode.export(d,receiver=True,error_ns=1)['local_complete'])

if __name__=="__main__":
    unittest.main()
