# SPDX-License-Identifier: GPL-2.0-or-later
"""Synthetic compact receipts only. All timing values and hashes are test data."""
from copy import deepcopy
from hashlib import sha256
from itertools import combinations
import unittest

if __package__:
    from . import socket_worker as sw
else:
    import socket_worker as sw

SYNTHETIC = ['AB','BA','AB','AB','BA','BA']


def fixture(order, saving=(8,4,4,4,4)):
    rows = []
    for pos, letter in enumerate(''.join(order)):
        user = 0
        points = []
        for j in range(6):
            if j:
                user += 80 - (saving[j-1] if letter == 'B' else 0)
            t = j*4_500_000_000
            points.append(dict(start_ns=t,end_ns=t+1_000_000,user_ticks=user,
                               system_ticks=100*j,worker='same'))
        spans = [dict(start_ns=r['end_ns']+1_000_000,end_ns=r['end_ns']+4_300_000_000)
                 for r in points[:-1]]
        rows.append(dict(arm='direct' if letter=='A' else 'both', pair=1+pos//2,
                         session_id=f'sys01-s1-e08-socket-five-p{pos//2+1:02d}-{pos%2+1}',
                         manifest_sha256=sha256(f'synthetic-{pos}'.encode()).hexdigest(),
                         boundaries=points, spans=spans, custody=True, service=True,
                         worker_hz=100, digests=[sw.deferred.ZERO]*5))
    return rows


class TestSocketWorker(unittest.TestCase):
    def test_scopes_and_input_preservation(self):
        rows = fixture(SYNTHETIC)
        original = deepcopy(rows)
        r = sw.reduce_pairs(rows,SYNTHETIC)
        self.assertEqual(rows,original)
        self.assertEqual(r['worker_ticks'],dict(direct=[900]*6,both=[876]*6))
        self.assertEqual(r['local_only']['exact']['numerator'],1)
        self.assertEqual(r['local_only']['lower95']['ms_per_get'],48)
        self.assertEqual([r['direct_minus_both'][p]['mean'] for p in
                          ('first','steady','cumulative')],[80,40,48])
        self.assertEqual([v['threshold_us_per_get'] for v in r['sensitivity']],[19700,39400,59100,98500])
        self.assertIsNone(r['service_decision'])
        self.assertIsNone(r['promotion'])
        self.assertFalse(r['fit_allowed'])

    def test_balanced_assignments(self):
        for rank,chosen in enumerate(combinations(range(6),3)):
            order = ['AB' if i in chosen else 'BA' for i in range(6)]
            if rank != 4:
                with self.assertRaises(ValueError):
                    sw.reduce_pairs(fixture(order), order)
                continue
            self.assertEqual(order, SYNTHETIC)
            for ticks, p in ((0,20),(-3,20),(2,1)):
                r = sw.reduce_pairs(fixture(order,(ticks,)*5), order)
                self.assertEqual(r['local_only']['exact']['numerator'],p)
                self.assertEqual(r['local_only']['effect']['mean']['ms_per_get'],10*ticks)
                self.assertEqual([s['lower95_above'] for s in r['sensitivity']],[ticks==2,False,False,False])

    def test_order_and_session_rejections(self):
        rows = fixture(SYNTHETIC)
        for labels in (['AB']*6,SYNTHETIC[:-1],SYNTHETIC[::-1],['A','B']*3):
            with self.assertRaises(ValueError):
                sw.reduce_pairs(rows,labels)
        for invalid in (rows[:-1],rows+rows[:1],rows[1:]+rows[:1]):
            with self.assertRaises(ValueError):
                sw.reduce_pairs(invalid,SYNTHETIC)
        for delta in (dict(arm='stock'),dict(arm='B'),dict(arm='both'),dict(pair=True),
                      dict(session_id=rows[1]['session_id']),
                      dict(worker_hz=100.0),dict(service=False),dict(custody=1),
                      dict(manifest_sha256=rows[1]['manifest_sha256']),dict(digests=[]),
                      dict(manifest_sha256='0'*64),dict(boundaries=None),dict(spans=[])):
            edited = deepcopy(rows)
            edited[0].update(delta)
            with self.subTest(delta=delta),self.assertRaises(ValueError):
                sw.reduce_pairs(edited,SYNTHETIC)

    def test_boundary_rejections(self):
        for delta in (None,dict(worker='changed'),dict(user_ticks=0),
                      dict(end_ns=99_000_000_000)):
            rows = fixture(SYNTHETIC)
            point = rows[-1]['boundaries'][3]
            rows[-1]['boundaries'][3] = None if delta is None else {**point,**delta}
            with self.assertRaises(ValueError):
                sw.reduce_pairs(rows,SYNTHETIC)

    def test_supplement_does_not_change_parent(self):
        import json
        from pathlib import Path
        path = (Path(__file__).resolve().parents[6] / 'wiki/docs/testing/evidence/eth06'
                / 'socket-stop-v1/supplement.json')
        contract = json.loads(path.read_bytes())
        rows = fixture(SYNTHETIC)
        nominal = sw.reduce_pairs(rows, SYNTHETIC)
        for row, entry in zip(rows[:6], contract['frozen_prefix'], strict=True):
            row['manifest_sha256'] = entry['manifest_sha256']
        for row, entry in zip(rows[6:], contract['tail_sessions'], strict=True):
            row['session_id'] = entry['session_id']
        with self.assertRaises(ValueError):
            sw.reduce_pairs(rows, SYNTHETIC)
        result = sw.reduce_supplement(rows, SYNTHETIC, path)
        self.assertEqual(result['local_only'], nominal['local_only'])
        self.assertIsNone(result['confirmatory_verdict'])
        self.assertEqual(result['parent_verdict'], 'interrupted')
        self.assertEqual(result['descriptive_mean_ms_per_get']['original_pairs'], 48)
        for pos, change in [(0, dict(manifest_sha256='1'*64)),
                            (6, dict(manifest_sha256=contract['excluded_manifest_sha256'])),
                            (6, dict(session_id=contract['excluded_session'])),
                            (11, dict(digests=[]))]:
            bad = deepcopy(rows)
            bad[pos].update(change)
            with self.assertRaises(ValueError):
                sw.reduce_supplement(bad, SYNTHETIC, path)
        with self.assertRaises(ValueError):
            sw.reduce_supplement(rows[:-1], SYNTHETIC, path)
        with self.assertRaises(ValueError):
            sw.reduce_supplement(rows, SYNTHETIC, Path(__file__))
