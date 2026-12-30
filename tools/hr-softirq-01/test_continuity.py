# SPDX-License-Identifier: GPL-2.0
"""Tests use the original ASYM records as immutable checks, never calibration."""
import json
from pathlib import Path
import unittest

from continuity import measure, contrast, probe_cost, rx84

E = Path(__file__).resolve().parents[2]/'wiki/docs/testing/evidence/asym-01-phy'


class Continuity(unittest.TestCase):
    def test_historical_copy(self):
        rows = json.loads((E/'v2/traces.json').read_text())
        a, b = [measure(r['rx']['gaps'], r['rx']['first']) for r in rows if r['mode']=='copy']
        self.assertAlmostEqual(a['delivered_MiB_s'], 103.646, places=3)
        self.assertAlmostEqual(b['delivered_MiB_s'], 90.029, places=3)
        self.assertEqual([x['all']['tails'][2]['n'] for x in (a,b)], [28, 70])
        self.assertEqual([round(x['all']['p99_ns']/1e6, 2) for x in (a,b)], [1.01, 7.41])
        self.assertIsNone(a['all']['start_mono'])

    def test_historical_ge1(self):
        for f in ('first','tail'):
            for r in json.loads((E/('v5/'+f+'.json')).read_text())['rows']:
                obs = measure(r['rx']['gaps'], r['rx']['first'],
                              burst=8 if r['mode']=='burst' else 0)
                self.assertAlmostEqual(obs['steady_MiB_s'], r['stats']['steady_MiB_s'])
                if r['mode']=='burst':
                    self.assertEqual((obs['internal']['n'], obs['boundary']['n']), (3584,511))
                    for t, record in obs['all']['tails'].items():
                        self.assertEqual(record['excess_ns'], obs['boundary']['tails'][t]['excess_ns']+
                                         obs['internal']['tails'][t]['excess_ns'])
                else:
                    self.assertEqual(obs['all']['tails'][2]['n'], {0:42, 2:38, 4:16, 6:33}[r['index']])

    def test_probe(self):
        records = [measure([100]*255, t, control=13) for t in (500, 3000, 1000)]
        self.assertFalse(probe_cost(*records)['within_envelope'])
        self.assertEqual(records[0]['all']['control_boundaries']['n'], 19)
        with self.assertRaises(ValueError):
            contrast(*records, records[0])

    def test_paced(self):
        gaps = [10_000_000 if x%8==0 else 1000 for x in range(1,4096)]
        a = measure(gaps, 5000, burst=8, busy_ticks=3)
        self.assertEqual(a['internal']['tails'][2]['n'], 0)
        self.assertEqual(a['boundary']['tails'][2]['n'], 511)
        self.assertEqual(a['boundary']['tails'][10]['n'], 0)
        self.assertEqual(a['frame_ms_MiB'], 30/256)
        same = contrast(a,a,a,a)
        self.assertEqual(same['excess_2ms_ms_GiB']['percent'], [None, None])
        self.assertFalse(same['steady_MiB_s']['repeatable_direction'])
        b = measure([1]*4095, 4000, burst=8)
        self.assertTrue(contrast(a,b,b,a)['steady_MiB_s']['repeatable_direction'])
        self.assertFalse(contrast(a,b,a,b)['steady_MiB_s']['repeatable_direction'])

    def test_first_block(self):
        d = dict(mib=16, gaps_ns=[1000]*255, start_mono_ns=5000, elapsed_ns=900000,
                 first_ns=100000, cpu_ns=10000)
        self.assertEqual(rx84(d)['first_block_ns'], 645000)
        for k, v in (('mib',1), ('first_ns',700000), ('gaps_ns',[5]), ('cpu_ns',-1)):
            with self.assertRaises(ValueError):
                rx84(dict(d, **{k:v}))
