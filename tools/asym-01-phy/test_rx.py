"""Offline regression for RX84 and separate diagnostic validity."""
from copy import deepcopy
from unittest import TestCase
import replay
from frames import frame

def record(mode):
    splice=mode=='splice'
    net=mode in replay.NET
    return dict(mode=mode,verified=mode=='full',cpu_ns=20000000 if mode!='base' else 0,
        elapsed_ns=9000+4095*10000, first_ns=3000 if net else 0, gaps_ns=[10000]*4095,
        mib=256, majflt=0, reads=4096 if net else 0, shorts=0, changed_B=0,
        pipe_B=65536 if splice else 0, drains=4096 if splice else 0,user_us=0,system_us=0)

class Cases(TestCase):
    def test_pairs(self):
        order=replay.RAM+replay.NET
        raw=list(map(record, order))
        result=replay.run(raw,order)
        self.assertEqual(len(replay.contrasts(result)),4)
        self.assertEqual(result[4]['first_block_ms'],.009)
        for i,k,v in ((0,'reads',10),(2,'mode','base'),(4,'verified',False),(4,'gaps_ns',[]),
                      (4,'mib',16),(4,'elapsed_ns',1),(5,'first_ns',0),(6,'changed_B',1),
                      (7,'pipe_B',0),(7,'drains',0),(8,'cpu_ns',0),(10,'majflt',1)):
            with self.subTest(i=i,k=k),self.assertRaises(ValueError):
                copy=deepcopy(raw)
                copy[i][k]=v
                replay.contrasts(replay.run(copy,order))
    def test_counter(self):
        f=frame(dict(before=['cpu 0 0 0 0 0 0 0 0 0 0','Tcp: missing'],
                     after=['cpu 5 6 7 1 2 4 2 1 1 1','Tcp: missing']))
        self.assertEqual(f['busy_ticks'],25)
        self.assertNotIn('Tcp',f)

class Report(TestCase):
    def test_extract(self):
        import report
        copies='rpc xdr128 rpc112 xdr112 continuous m0 m8 m12 m16 m20 m24 m28 half matched packed pages112 xdrpages pages'.split()
        order=replay.RAM+replay.NET
        rows=replay.run(list(map(record, order)),order)
        for r in rows:
            r['tcp']={'sender':None}
        data={'rows':rows,'copies':[dict(mode=k,cpu_ns=32000000,wall_ns=36000000) for k in copies+copies[::-1]]}
        got=report.report(data)
        self.assertEqual(got['copy_cpu_ms_MiB']['rpc'],[2,2])
        self.assertEqual(len(got['rx']),8)
        self.assertIsNone(got['rx'][0]['retrans_per_GiB'])
        rows[5]['tcp']={'sender':dict(delta={'total_retrans':4},retrans_per_GiB=16)}
        self.assertEqual(report.report(data)['rx'][1]['retrans_per_GiB'],16)
        rows[5]['tcp']['sender']['retrans_per_GiB']=0
        with self.assertRaises(ValueError):
            report.report(data)
