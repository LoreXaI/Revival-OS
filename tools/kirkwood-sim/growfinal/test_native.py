# SPDX-License-Identifier: GPL-3.0-or-later
"""Cross-check archived ARM runs without the private images."""
import hashlib
import json
from pathlib import Path
import unittest

from .native_results import LARGE, SMALL, use

OUT = Path(__file__).resolve().parents[3] / 'wiki/docs/testing/evidence/grow-final-01/v2'
ALL = ('G512', 'E256', 'NG', 'NE', 'M1')


def load(name):
    return json.loads((OUT / (name+'.json')).read_text())


class Native(unittest.TestCase):
    def test_denominators(self):
        for name, labels in [('use', LARGE), ('brief', SMALL)]:
            data = load(name)['modes']
            self.assertCountEqual(data, ALL)
            for rec in data.values():
                self.assertCountEqual(rec['rows'], labels)
                for k, row in rec['rows'].items():
                    c = row['counts']
                    self.assertEqual(row['member_ios'], c[1]+c[4])
                    self.assertEqual(c[-1], 0)
                    self.assertEqual(row['events'].get('G', 0), len(row['grants']))
                    if name != 'use':
                        continue
                    self.assertEqual(row['ns'], sum(row['gap_ns']))
                    if k != 'disk 512':
                        calls, tx, recv = row['rpc']
                        self.assertEqual(calls, tx)
                        self.assertEqual(recv-128*calls, row['bytes'])
                    before = min(row['bytes']//4096, 117*256)
                    for key, pages in [('before117', before), ('from117', row['bytes']//4096-before)]:
                        band = row[key]
                        self.assertEqual(sum(map(sum, band['first'])) + band['unclassified'], pages)
                        self.assertEqual(band['repeat'], 0)
                        self.assertLessEqual(band['skipped_marker'], band['skip'])
                    if k == 'exact 128':
                        self.assertEqual(row['before117']['first'][0][0], 5120)
                        self.assertEqual(row['member_ios'], 0)
                        self.assertFalse(row['grants'])
        with self.assertRaises(ValueError):
            use('0 '*23)
        with self.assertRaises(ValueError):
            use('0 '*23+'-1')

    def test_first_marker_and_reentry(self):
        brief = load('brief')['modes']
        for m, first, resume in zip(ALL, (4128,4128,32,32,288), (8384,8384,192,192,704), strict=True):
            rows = brief[m]['rows']
            self.assertEqual(rows['edge 14']['grants'][:2], [first, resume])
            self.assertFalse(rows['local 256']['grants'])
            self.assertEqual(rows['brief 132']['extra_KiB'], 636 if first == 32 else 252)
            self.assertEqual(rows['brief 16384']['extra_KiB'], 128 if first == 4128 else 256)
            self.assertEqual(bool(rows['perm 1']['grants']), first < 4128)

    def test_ownership(self):
        cases = load('alias')['cases']
        live = load('use')['modes']
        for m in ALL:
            obs = live[m]['rows']['disk 512']
            self.assertFalse(obs['grants'])
            self.assertEqual(obs['before117']['jobs'], [7 if m == 'NE' else 5, 0])
            if m == 'M1':
                continue
            self.assertEqual(len(cases[m]['probes']), 17)
            changes = [r[:2] for r, ref in zip(cases[m]['probes'], cases['Linux']['probes'],
                                                strict=True) if r != ref]
            self.assertEqual(changes, [[128,128],[128,256],[256,128]] if m == 'NE' else [])
        cost = load('native_cost')
        self.assertEqual(hashlib.sha256((OUT/'arm.json').read_bytes()).hexdigest(), cost['arm_sha256'])
        self.assertEqual(cost['layout']['file_ra_state'], 32)
        for m in ('NG','NE'):
            self.assertEqual(len(cases[m]['guards']), 24)
            self.assertNotIn('grow_pages', load('arm')[m]['full'])
            self.assertTrue(cost['objects'][m]['same_as_readahead_only'])
            phases = load('md')['observations'][m]['checks']['buffered']
            for name in ('healthy','check','degraded','recover','restored'):
                self.assertEqual(len(phases[name]['grants']), 7 if name in ('healthy','restored') else 0)
