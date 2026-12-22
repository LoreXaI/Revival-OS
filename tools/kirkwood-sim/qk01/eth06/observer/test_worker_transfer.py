# SPDX-License-Identifier: GPL-2.0-or-later
"""Standalone or package smoke tests against the published compact evidence."""
import json
from pathlib import Path
import unittest

from eth06.observer.cumulative import session
if __package__:
    from . import worker_transfer as wt
else:
    import worker_transfer as wt


BASE = Path(session.__file__).resolve().parents[6]/'wiki/docs/testing/evidence'


class Transfer(unittest.TestCase):
    def test_scopes(self):
        r = wt.replay(BASE)
        self.assertIsNone(r['score'])
        self.assertFalse(r['fit_allowed'])
        self.assertEqual(r['worker_anchor_imputed_ns'],105065447)
        self.assertEqual(r['groups']['R2']['pair_ids'], [1,2])
        self.assertEqual(r['groups']['R3']['pair_ids'], [3,4,5,6])
        w = r['groups']['all']['worker']
        self.assertEqual(w['cumulative']['observed_minus_anchor_mean_ms_get'],27.60122)
        self.assertAlmostEqual(w['first']['saving_mean_ms_get']+4*w['steady']['saving_mean_ms_get'],
                               5*w['cumulative']['saving_mean_ms_get'],places=4)
        tcp = r['groups']['all']['secondary_same_sessions']
        self.assertEqual([v['tcp_totals']['pc']['total_retrans'] for v in tcp.values()],[8,12])
        self.assertEqual(sum(v['useful_mib'] for v in tcp.values()),2940)

    def test_invalid_receipts(self):
        def read(name):
            return json.loads((BASE/'eth06/worker-five-v1'/(name+'.json')).read_bytes())
        for key in ('continuation','observations','tcp','secondary'):
            a = [read(k) for k in ('observations','continuation','worker','tcp','secondary')]
            if key == 'continuation':
                a[1]['stop']['frames'] = 1
            if key == 'observations':
                a[0][1]['boundaries'][1] = None
            if key == 'tcp':
                a[3]['rows'][1]['arm'] = 'stock'
            if key == 'secondary':
                a[4]['metrics']['throughput_mib_s']['stock']['raw'][0] = 0
            with self.subTest(key=key), self.assertRaises(ValueError):
                wt.summarize(*a,105.065447)

    def test_incomplete(self):
        with self.assertRaises(ValueError):
            wt.compare_model([],105065447,{},raw=True)
        with self.assertRaises(ValueError):
            wt.pinned(BASE/'eth06/combined-v1/manifest.json',wt.WORKER)
