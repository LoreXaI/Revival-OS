# SPDX-License-Identifier: GPL-3.0-or-later
import unittest
import json

from .measured import ROOT
from .rpc.analysis import analyse, delivery
from .rpc.capture import rpc


class TestGeometry(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        def read(name):
            return json.loads((ROOT.parent/'nfs-v1'/(name+'.json')).read_bytes())
        cls.phy, cls.g, cls.series = map(read, ['physical','guest','series'])
        cls.a = analyse(cls.phy,cls.g,cls.series)
        cls.expected = read('analysis')

    def test_replay(self):
        self.assertEqual(json.loads(json.dumps(self.a)),self.expected)
        self.assertEqual(len(self.a['reference']),22)
        self.assertEqual(len(self.a['validation']),7)

    def test_large_rpc_independent_of_source(self):
        for store in ('ram','data'):
            eof = [r for r in self.g['cross']['rows'] if r['store']==store and not r['offset_MiB']]
            self.assertEqual([r['ops'] for r in eof],[256,128,128,128,128,256])
            self.assertTrue(all(bool(r['md_reads'])==(store=='data') for r in eof))
            self.assertEqual([r['limit_KiB'] for r in self.g['depth']['rows']
                              if r['store']==store and r['step_KiB']==128],[128,256,512,1024,128])
        for r in self.g['volume']['rows']:
            if r['limit_KiB'] >= 1024:
                self.assertLess(r['readpages'],r['ops'])
                self.assertEqual(r['ops'],128)
        self.assertEqual([r['ops'] for r in self.g['long']['rows']],[2116,1058,1059,1061,2121])

    def test_order_is_not_identified(self):
        for key,peak in [('nfs-1',178),('nfs-4',95)]:
            v = self.a['physical'][key]
            self.assertEqual(v['delivery']['max_at'],peak)
            cuts = v['hypotheses']['first_bin_if_one_switch']
            self.assertEqual(cuts[0][-1],peak)
            self.assertFalse(cuts[1][0]<=peak<=cuts[1][1])
            self.assertEqual(len(v['hypotheses']['examples']),4)

    def test_outstanding(self):
        for sample in self.phy.values():
            if 'server' in sample:
                c = sample['client']
                self.assertEqual(c['sends']-c['receives'],1)
                self.assertEqual(c['pages']*4-c['server_B']//1024,128)
        self.assertEqual(self.series['rows']['06-seq128']['blocks']['rd1'][:4],[1,0,128,396])

    def test_bad_trace(self):
        with self.assertRaises(ValueError):
            delivery([5,-1])
        with self.assertRaises(ValueError):
            rpc({'read':[0]*9},{'read':[1,2]+[0]*7})
