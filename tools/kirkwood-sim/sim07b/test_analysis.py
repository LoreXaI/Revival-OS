# SPDX-License-Identifier: GPL-3.0-or-later
import unittest
from . import raid, ramp, chronology, geometry
from .forecast import forecast


class Analysis(unittest.TestCase):
    def test_guest(self):
        r=raid.validation()
        self.assertTrue(r['passed'] and r['continuity'])
        self.assertEqual(len(r['rows']),5)
        self.assertLess(r['mae'],.016)
        first,eight,_,sixteen,last=r['rows']
        self.assertEqual(eight['estimate'],forecast(8,first['lead']['cpu']['ticks'],
                          eight['lead']['cpu']['ticks'],eight['lead']['read_mib']))
        sixteen['rate']=eight['rate']
        self.assertFalse(raid.evaluate(r['rows'])['tests']['order'])
        self.assertIsNone(last['estimate'])

    def test_missing_progress(self):
        empty=[0]*8
        for obs in ([0,1],[1,-1],[1],[1,1]):
            with self.assertRaises(ValueError):
                forecast(32,empty,empty,obs)
        with self.assertRaises(ValueError):
            forecast(32,[0,0,0,50,0,0,0,0],[0,0,10,40,0,0,0,0],[0,5])

    def test_tail(self):
        r=chronology.report()
        self.assertEqual(r['all']['n'],512)
        self.assertEqual(r['block189']['median_poll_remaining_ns'],50935)
        self.assertEqual(r['all']['over_1ms'],15)
        self.assertEqual(r['no_intermediate']['over_1ms']+r['same_advance']['over_1ms'],15)
        self.assertEqual(r['above_ns']['3000000']['ids'],[189,209,251])

    def test_guest_geometry_and_isocost(self):
        d=geometry.report()
        g=d['guest86']
        self.assertEqual(sorted(r['depth'] for r in g),[1]*5+[2,8,9,16,18])
        for r in g:
            self.assertEqual(len(r['bins_8mib_ns']),6)
            if r['depth']==1:
                self.assertAlmostEqual(r['qd1_added_once']['0']['rate'],r['rate'])
                self.assertAlmostEqual(r['qd1_added_once']['200']['worst_ms'],r['worst_ms']+200)
        for a,b in zip(d['hypothetical'][::2],d['hypothetical'][1::2]):
            self.assertFalse(a['split'])
            self.assertTrue(b['split'])
            for key in ('ops','production_cpu_us','engine_plus_dma_us'):
                self.assertEqual(a[key],b[key])
            for row in (a,b):
                self.assertEqual(sum(row['until_tx_us'])+sum(row['tx_to_sink_us']),row['duration_us'])

    def test_future_does_not_change_prefix(self):
        # The first three offers coincide. A jump on a later boundary is hidden.
        a,b=[ramp.sequence('rx','base',jump) for jump in (False,True)]
        self.assertEqual(a['rows'][:3],b['rows'][:3])
        self.assertNotEqual(a['rows'][3:],b['rows'][3:])
        for trace in (a,b):
            self.assertTrue(all(0<=r['busy_pct']<=100 for r in trace['rows']))
            tests=ramp.evaluate([trace])
            self.assertEqual(len({sum(t.values()) for t in tests.values()}),1)
