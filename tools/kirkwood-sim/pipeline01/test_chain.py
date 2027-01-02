# SPDX-License-Identifier: GPL-3.0-or-later
import unittest
from .chain import simulate
from .replay import phase_delay,archived,compare
from .cache import replay

class Pipeline(unittest.TestCase):
    def test_calendar(self):
        ref=simulate(64,1)
        self.assertEqual((ref['MiB_s'],ref['grants'],ref['unused_KiB']),(60.337,627,384))
        self.assertEqual(simulate(128,4)['MiB_s'],98.279)
        self.assertGreater(simulate(256,2,phase=-128)['MiB_s'],98)
        self.assertLess(simulate(256,2)['MiB_s'],70)

    def test_conservation(self):
        for size in (128,256):
            for d in (-128,-64,0,64):
                r=simulate(size,phase=d,trace=True)
                self.assertLessEqual(r['overlap_ms'],r['wire_ms'])
                self.assertEqual(r['ack_tail_ms'],.2)
                for s in r['before_grant']:
                    self.assertLessEqual(s['accepted_KiB'],s['requested_KiB'])
                    self.assertEqual(s['cache_filled_KiB']+s['storage_pending_KiB'],s['marker_KiB']+128)
                self.assertLess(abs(r['MiB_s']-simulate(size,cell=4,phase=d)['MiB_s']),.1)

    def test_identical_queued(self):
        a,b=[simulate(256,phase=d,trace=True) for d in (0,-128)]
        self.assertGreater(b['MiB_s']-a['MiB_s'],28)
        self.assertLess(abs(a['whole_RPC_KiB']-b['whole_RPC_KiB']),1)
        for r in (a,b):
            self.assertEqual(r['before_grant'][-1]['queued_or_sending_KiB'],256)

    def test_offset(self):
        self.assertEqual([phase_delay(i) for i in [4128,4176]],[0,128])
        for phase in (-128,-64,0,64,128,192):
            for size in (16384,16576,17408):
                r=simulate(64,phase=phase,stop=size)
                self.assertTrue(0<=r['unused_KiB']<640)

    def test_limits(self):
        s=simulate(256,phase=-128,socket=128,ack_us=2000)
        self.assertLess(s['MiB_s'],50)
        self.assertEqual(simulate(fault='disconnect')['useful_KiB'],96*1024)
        self.assertEqual(simulate(fault='EIO')['emitted_KiB'],96*1024)
        self.assertEqual(simulate(disk=0)['grants'],0)
        self.assertLess(simulate(wire=25)['MiB_s'],25.01)
        self.assertAlmostEqual(simulate(fault='park')['total_ms']-simulate()['total_ms'],400)

    def test_physical(self):
        data=archived()
        r=data['rows']
        self.assertEqual([r[k]['ops'] for k in ('bdi-1-128','bdi-2-256','bdi-3-256','bdi-4-128')],
                         [2112,1056,1056,2112])
        self.assertGreater(r['03-l1024']['proxy_KiB'],r['02-l256']['proxy_KiB'])
        self.assertLess(r['03-l1024']['MiB_s'],r['02-l256']['MiB_s']-10)
        self.assertLess(compare(data)['hot'][128]['additional_ms_MiB_at_98'],2.6)
        self.assertEqual([r[k]['member_reads'] for k in ('07-ref','http-followup/http-cold')],[[627,0]]*2)

    def test_holes(self):
        data=replay()
        for row in (data['bdi-1-128'],data['bdi-2-256']):
            a,b=row['compatible']
            self.assertEqual(a['requests'],b['requests'])
            self.assertEqual(a['cold_KiB'],b['cold_KiB'])
            self.assertGreater(b['wide_windows'],a['wide_windows'])
            self.assertEqual(row['refault'],row['pages'])
        self.assertEqual(data['bdi-2-256']['stalls'][0][0],28)

    def test_closed_model(self):
        from .boundaries import suite
        d=suite()['closed_model_only']
        self.assertEqual(d['bdi2_initial_missing_pages'],[265,6020])
        self.assertEqual(d['bdi2_recycled_at_least_pages'],8691)

    def test_partition(self):
        rows=archived()['rows']
        for k,r in rows.items():
            slow=r['over350_MiB_ms']
            t=sum(v for _,v in slow)+(264-len(slow))*1000/r['other_steps_MiB_s']
            self.assertAlmostEqual(r['MiB_s'],264000/(t+r['trailer_ms']),delta=.0001)
        self.assertEqual([i for i,_ in rows['06-seq128']['over350_MiB_ms']],[3,5])
        self.assertEqual([i for i,_ in rows['bdi-2-256']['over350_MiB_ms']],[28])
