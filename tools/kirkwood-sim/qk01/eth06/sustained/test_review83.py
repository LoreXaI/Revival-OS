# SPDX-License-Identifier: GPL-3.0-or-later
"""Reject mixed clocks, partial delivery or a reused F4 reserve in the published reduction."""
import json
from pathlib import Path
import unittest

from .compare83 import compare
from .review83 import concurrent, equal_offer, matrix, review, sizes

DATA = Path(__file__).resolve().parents[5] / 'wiki/docs/testing/evidence/eth06/turn83-v1'


def load(item):
    return json.loads((DATA / (item + '.json')).read_bytes())


class Turn83(unittest.TestCase):
    def test_published(self):
        review(DATA)

    def test_smb_offset(self):
        limits = load('limits')['results']
        limits[1]['rows'][1][0] -= 1
        with self.assertRaisesRegex(ValueError, 'offset'):
            sizes(limits)

    def test_rank_is_derived(self):
        data = load('dual-h3')
        frozen = (DATA/'forecast.json').read_bytes()
        data['series'][1]['tx']['tcp']['data_segs_out'] += 1
        self.assertEqual(compare(data, frozen)['rank_between_ports'], 'ge1_more')

    def test_reserve(self):
        frozen = (DATA/'forecast.json').read_bytes()
        for field in ('mss', 'retrans', 'overlap', 'bytes', 'release', 'forecast', 'selection'):
            with self.subTest(field=field), self.assertRaises(ValueError):
                data = load('dual-h3')
                tx = data['series'][0]['tx']
                if field == 'mss':
                    tx['mss'][1] -= 1
                elif field == 'retrans':
                    tx['tcp']['total_retrans'] = tx['tcp']['data_segs_out']
                elif field == 'overlap':
                    data['overlap_ns'] -= 1
                elif field == 'bytes':
                    tx['tcp']['bytes_acked'] -= 1
                elif field == 'release':
                    data['returned']['tcp_cleanup'] = False
                elif field == 'selection':
                    data['fit_allowed'] = True
                compare(data, frozen + (b' ' if field == 'forecast' else b''))

    def test_dispatch_and_direction(self):
        for field in ('sender', 'port', 'role', 'span_ns'):
            with self.subTest(field=field), self.assertRaises(ValueError):
                trial = load('matrix-83i')
                trial['groups'][0]['series'][0][field] = [1, 2] if field == 'span_ns' else 'x'
                matrix(trial, ['rx-rx', 'tx-rx', 'rx-tx'], 2)

    def test_return_order(self):
        record = load('qd83')
        rows = record['results'][0]['rows']
        self.assertGreater(rows[0][1], rows[1][1])
        rows[0][2], rows[1][2] = rows[1][2], rows[0][2]
        with self.assertRaisesRegex(ValueError, 'client order'):
            concurrent(record, load('limits')['results'])

    def test_same_dose(self):
        sample = load('singles')
        sample['series'][1]['offer_MiB_s'] = 2
        with self.assertRaisesRegex(ValueError, 'single'):
            equal_offer(sample, load('dual-h3'), load('matrix-83i'))
