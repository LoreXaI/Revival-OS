# SPDX-License-Identifier: GPL-3.0-or-later
from hashlib import sha256
import unittest

from .delivery92 import HEADER, MIB, SIZE, ZERO, project
from .session92 import abba


def fixture(cap):
    tree = ['seq,offset,length,tree_id']
    lines = [','.join(HEADER)]
    def emit(event, **kw):
        t = len(lines)*1_000_000
        r = dict.fromkeys(HEADER, 0)
        r.update(start_ns=t,end_ns=t+1,stat_ns=t+2,event=event,**kw)
        lines.append(','.join(str(r[k]) for k in HEADER))
    emit('begin', length=SIZE, result=cap)
    for i,off in enumerate(range(0,SIZE,cap),1):
        n = min(cap,SIZE-off)
        tree.append(f'{i},{off},{n},5')
        service = dict(cipher_id=1,max_read=cap)
        emit('eligible',**service)
        emit('submit',seq=i,offset=off,length=n,result=-1,credit_pre=8192,
             credit_post=8192-n//65536,**service)
        emit('recv',seq=i,offset=off,length=n,result=n,**service)
        emit('sink',offset=off,length=n,result=n,file_bytes=off+n)
    emit('end',length=SIZE,result=SIZE,file_bytes=SIZE)
    return tuple(('\n'.join(x)+'\n').encode() for x in (lines,tree))


def read(raw,tree,cap):
    return project(raw,tree,name='fixture',trace_sha256=sha256(raw).hexdigest(),
                   tree_sha256=sha256(tree).hexdigest(),digest=ZERO,cap=cap,window=cap)


class Delivery(unittest.TestCase):
    def test_equal_dose(self):
        for cap,n in ((MIB,49),(8*MIB,7)):
            r=read(*fixture(cap),cap)
            self.assertEqual((r['eligible'],r['max_depth'],r['peak_B']),(n,1,cap))
            self.assertIsNone(r['sink_metrics']['minima']['5'])

    def test_refuse(self):
        raw,tree=fixture(MIB)
        for bad in (raw[:-40],raw.replace(b',eligible,',b',blocked,',1),
                    raw.replace(b',recv,1,',b',recv,2,',1),
                    raw.replace(b',8176,',b',8175,',1)):
            with self.assertRaises(ValueError):
                read(bad,tree,MIB)
        with self.assertRaises(ValueError):
            read(raw,tree.replace(b',5\n',b',6\n',1),MIB)
        with self.assertRaises(ValueError):
            read(raw,tree,8*MIB)

    def test_order(self):
        rows = [dict(id='eth06-f6-92-d-'+k, trace_sha256=k, cap_B=n*MIB,window_B=n*MIB,
                     peak_reads=1,max_gap_ns=g,max_between_ns=g,first_ns=g,MiB_s=1,
                     minima={'1':None,'5':None},worker={'worker_ms':1},
                     system_wider={'busy_ns':1},tcp={'nas':{'total_retrans':0}})
                for k,n,g in [('a8',8,9),('b1',1,5),('b2',1,7),('a2',8,6)]]
        self.assertEqual([r['max_gap_ns'] for r in abba(rows)],[-4,1])
        with self.assertRaises(ValueError):
            abba(rows[::-1])
