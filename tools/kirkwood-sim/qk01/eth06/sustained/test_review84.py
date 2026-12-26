# SPDX-License-Identifier: GPL-3.0-or-later
import json
from pathlib import Path
import unittest

from .review84 import guest, physical, replay

DATA = Path(__file__).resolve().parents[5] / 'wiki/docs/testing/evidence/eth06/turn84-v1'


def load(item):
    return json.loads((DATA / (item + '.json')).read_bytes())


class Turn84(unittest.TestCase):
    def test_published(self):
        actual = replay(DATA)
        self.assertEqual(actual, load('reduced'))
        self.assertEqual(actual['plateau'][1]['total_retrans'], 616)
        self.assertIsNone(actual['ladder'][2]['min_1s_MiB_s'])
        self.assertEqual([x['max_outstanding'] for x in actual['guest']], [2, 16, 64, 64, 16, 2])

    def test_invalid_physical(self):
        for key, value in [('port', 'ge1'), ('progress', []), ('size_B', 0),
                           ('time', [0, 0, 0, 0]), ('offer_MiB_s', 4)]:
            data = load('plateau-84a')
            data['rows'][0][key] = value
            with self.assertRaises(ValueError):
                physical(data, 256)

    def test_guest_integrity(self):
        for key, value in [('digest', ''), ('rows', []), ('duration_ns', 0), ('max_read_KiB', 0)]:
            data = load('qd84')
            data['results'][2][key] = value
            with self.assertRaises(ValueError):
                guest(data)

    def test_guest_service_intervals(self):
        for case in load('parallel-arm')['cases']:
            self.assertTrue(case['guest_root_unchanged'])
            self.assertEqual(len(case['sinks_ns']), 7)
            self.assertLess(case['sinks_ns'][0], case['tls_start_ns'])
            self.assertLess(case['tls_start_ns'], case['tls_end_ns'])
            self.assertLess(case['tls_end_ns'], case['sinks_ns'][-1])
            self.assertEqual(case['https']['bytes'], 4 << 20)
            self.assertEqual(case['smb_B'], 49 << 20)

    def test_previous_decisions_kept(self):
        import csv
        scope = json.loads((DATA.parent / 'scope-v3/coverage.json').read_bytes())
        old = json.loads((DATA.parent / 'pre-f6-v1/review.json').read_bytes())
        with (DATA / 'review-84.csv').open(encoding='utf-8') as f:
            rows = list(csv.reader(f))[1:]
        self.assertEqual(len(rows), 38)
        self.assertEqual({row[0] for row in rows}, set(scope['objective_status']))
        for key, goal, status, finding, _ in rows:
            if key.startswith('F6.'):
                self.assertEqual(status, 'reserved')
            else:
                previous = old['positions'][key]
                self.assertEqual((goal, status, finding), (previous['objective'], previous['scope'],
                                                           previous['finding']))

    def test_historical_only(self):
        model = load('historical-H3')
        mods = load('module-check')
        self.assertEqual(model['reference_sha256'], mods['H3'])
        self.assertEqual(len(mods['matching']), 49)
        self.assertFalse(mods['other'] or mods['module_load'])
        self.assertEqual(model['observed_T0_pairs'], 0)
        self.assertFalse(model['live_authorization'])
        self.assertEqual(model['padded_prefix_B'] - model['probe_B'], 164924)

    def test_balance_84e(self):
        import csv
        import hashlib
        from collections import Counter

        folder = DATA.parent / 'balance84-v1'
        def rows(path, delimiter=','):
            with path.open(encoding='utf-8', newline='') as stream:
                return list(csv.DictReader(stream, delimiter=delimiter))

        original = rows(DATA.parent / 'operational-v1/objectives.tsv', '\t')
        history = rows(DATA.parent / 'mixed84-v1/review-84e.csv')
        current = rows(folder / 'obiettivi.csv')
        ids = [row['id'] for row in current]
        self.assertEqual(len(ids), 38)
        self.assertEqual(len(set(ids)), 38)
        self.assertEqual(ids, [row['id'] for row in history])
        self.assertEqual([(r['id'], r['obiettivo_rev14']) for r in current],
                         [(r['id'], r['objective']) for r in original])
        manifest = json.loads((folder / 'manifest.json').read_bytes())
        for name, digest in manifest['sources'].items():
            self.assertEqual(hashlib.sha256((DATA.parent / name).read_bytes()).hexdigest(), digest)
        totals = {f'F{i}': Counter() for i in range(7)}
        for row in current:
            self.assertTrue(all(row.values()))
            phase = row['id'].split('.')[0]
            self.assertEqual(row['stato_84e'] == 'riservato', phase == 'F6')
            totals[phase][row['stato_84e']] += 1
        self.assertEqual(totals, manifest['by_phase'])
        self.assertEqual(totals['F6'], {'riservato': 3})
