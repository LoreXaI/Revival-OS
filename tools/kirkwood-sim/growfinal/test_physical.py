# SPDX-License-Identifier: GPL-3.0-or-later
import json
import unittest
from unittest.mock import patch

from dataset import audit
from . import physical as phy


class GrowPhysical(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lots = phy.load()
        cls.results = phy.report(cls.lots)

    def test_published(self):
        path = phy.STORE/'phy-v1/summary.json'
        self.assertEqual(self.results,json.loads(path.read_bytes()))
        self.assertEqual(self.results['active'],'E256-M16')
        self.assertAlmostEqual(self.results['spread_P2_P4_P5']['MiB_s']['change_pct'],-61.74,2)

    def test_geometry_and_frame(self):
        pair = self.results['profiles']['P2']
        self.assertEqual(pair['reference'],'G512-clean')
        for mode,reads,rate,p99 in [('G512',1075,58.39,45.94),('M16',747,77.65,25.45)]:
            row = pair[mode]
            self.assertEqual((row['READ'],row['nfsd_READ'],row['sectors']),(2112,2113,541696))
            self.assertEqual((row['n'],row['reads']),(2,reads))
            self.assertAlmostEqual(row['MiB_s'],rate,2)
            self.assertAlmostEqual(row['p99_ms'],p99,2)
        self.assertEqual(pair['M16']['stalls50'],0)
        self.assertEqual(pair['G512']['stalls50'],7)

    def test_keep_negatives_and_separate_followup(self):
        p = self.results['profiles']
        self.assertEqual(p['P10']['reference'],'G512-rsync')
        self.assertEqual(p['P10']['M16']['n'],2)
        self.assertEqual(p['P10']['M16']['reads'],1467)
        self.assertEqual(len(self.results['additional_P10']),3)
        self.assertEqual(p['P3']['M16']['n'],3)
        self.assertGreater(p['P3']['delta']['p99_ms'],34)
        for k in ('P7','P8'):
            self.assertGreater(p[k]['delta']['p99_ms'],0)
        diag = self.results['diagnostic_only']
        self.assertGreater(diag['P2']['metrics']['reads']['model_delta'],0)
        self.assertLess(diag['P2']['metrics']['reads']['measured_delta'],0)
        self.assertLess(diag['P3']['metrics']['p99_ms']['model_delta'],0)

    def test_clocks_and_join(self):
        c = phy.campaign(self.lots)
        audit(c.data)
        self.assertEqual(len(c.data['windows']),86)
        self.assertTrue(all(not r['assumptions']['fit_allowed'] for r in c.data['runs']))
        self.assertTrue(all('cpu_ms_MiB' not in w['metrics'] for w in c.data['windows']))
        data = phy.supplements(c,self.lots)
        rows = [json.loads(line) for line in data['timeline.jsonl'].splitlines()]
        self.assertEqual(len({r['run_id'] for r in rows}),43)
        self.assertEqual(len(data['matrix.tsv'].splitlines()),44)

    def test_isolated_services_are_not_production_baselines(self):
        self.assertEqual(set(self.results['excluded_as_performance_reference']),
                         {'smb_cesa','https_chacha20'})
        self.assertEqual(phy.SCOPES['P6'],'http_range')
        with self.assertRaisesRegex(ValueError,'physical series only'):
            phy.report(dict(self.lots,services=[]))

    def test_invalid_archive(self):
        with patch.object(phy.Path,'read_bytes',return_value=b'{}'):
            with self.assertRaisesRegex(ValueError,'physical archive'):
                phy.load()
