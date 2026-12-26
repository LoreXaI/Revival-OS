# SPDX-License-Identifier: GPL-3.0-or-later
"""Functional service checks and negative replay cases. No acquisition."""
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from . import services as s

ROOT = Path(__file__).resolve().parents[5] / 'wiki/docs/testing/evidence/eth06'
MIB = s.MIB


def evidence(name):
    return json.loads((ROOT / (name+'.json')).read_bytes())


class Geometry(unittest.TestCase):
    def test_provider_and_socket_calls(self):
        for cap, reads, per_pass, calls in ((8192, 7, 423, 1776), (4096, 13, 429, 1872),
                                           (1024, 49, 441, 2352), (256, 196, 588, 4704)):
            row = s.geometry(49*MIB, cap*1024)
            self.assertEqual(row['reads'], reads)
            self.assertEqual(row['cbc'], per_pass)
            self.assertEqual(row['ecb'], per_pass)
            self.assertEqual(row['message_calls'], calls)
            self.assertEqual(row['stock_calls'] - calls, 2 * row['saved_pairs'])
        self.assertEqual(s.geometry(49*MIB, 8*MIB)['saved_pairs'], 832)

    def test_short_tail_and_separate_batch_prefixes(self):
        cap = 8*MIB
        below = s.geometry(cap + 130992, cap)
        above = s.geometry(cap + 130993, cap)
        self.assertEqual(below['outside_s1'], 1)
        self.assertEqual(below['message_calls'], s.geometry(cap, cap)['message_calls'])
        self.assertEqual(above['eligible'], 2)
        split = s.geometry(245617, cap)
        self.assertEqual((split['cbc'], split['ecb']), (3, 2))

    def test_long_and_illegal_sizes(self):
        row = s.geometry(4097*MIB, 8*MIB)
        self.assertEqual((row['reads'], row['tail_B'], row['cbc']), (513, MIB, 35337))
        for size, limit in ((False, 1), (1, 0), (1, 8*MIB+1), (0, 1), (2**64, 1)):
            with self.assertRaises(ValueError):
                s.geometry(size, limit)

    def test_same_rate_different_delivery(self):
        single, pair = [s.cadence(49*MIB, 8*MIB, 12*MIB, k) for k in (1, 2)]
        self.assertEqual(single['duration_ns'], pair['duration_ns'])
        self.assertEqual((single['deliveries'], pair['deliveries']), (7, 4))
        self.assertEqual((single['min_1s_MiB_s'], pair['min_1s_MiB_s']), (8, 0))
        self.assertIsNone(pair['min_5s_MiB_s'])
        self.assertEqual(pair['max_gap_ns'], 1333333334)
        self.assertEqual(s.cadence(4097*MIB, MIB, 12*MIB, 1)['min_5s_MiB_s'], 12)
        for rate, group in ((0, 1), (1, 0), (1, True)):
            with self.assertRaises(ValueError):
                s.cadence(MIB, MIB, rate, group)


class Replay(unittest.TestCase):
    def test_reproducible_and_separate(self):
        data = s.report(ROOT)
        dump = json.dumps(data, sort_keys=True, allow_nan=False)
        self.assertEqual(dump, json.dumps(s.report(ROOT), sort_keys=True, allow_nan=False))
        self.assertFalse(data['fit_allowed'])
        self.assertIsNone(data['promotion'])
        h3, guest = data['physical_h3'], data['guest_arm926']
        self.assertEqual(h3['stock03']['provider'], 'marvell')
        self.assertFalse(h3['stock03']['timing_eligible'])
        self.assertEqual([x['outstanding'] for x in h3['p4_81d']], [2, 1])
        self.assertEqual([x['min_MiB_s']['1'] for x in h3['p4_81d']], [0, 8])
        self.assertEqual([round(x['max_gap_in_full_read_periods'], 3)
                          for x in h3['p4_81d']], [1.912, 1.049])
        self.assertEqual(h3['p4_84c']['envelope_end_margin_pc_ns'], 988761130)
        self.assertIsNone(h3['p4_84c']['latency_delta_ns'])
        self.assertIsNone(h3['cgi_on_stock']['cpu_ns'])
        self.assertFalse(h3['f1111_one_block']['scored'])
        self.assertIsNone(h3['sd1_10']['throughput_MiB_s'])
        self.assertEqual([x['default_depth'] for x in guest['turn83']], [2, 4, 16, 16, 4, 2])
        self.assertEqual([x['max_outstanding'] for x in guest['turn84']], [2, 16, 64, 64, 16, 2])
        self.assertEqual([x['owner_checked'] for x in guest['mixed']], [False, True])

    def test_source_pin(self):
        with patch.dict(s.SOURCES, {'mixed84-v1/mixed': '0'*64}):
            with self.assertRaisesRegex(ValueError, 'input changed'):
                s.report(ROOT)

    def test_bad_provider_or_return(self):
        for name, value in (('cbc', 422), ('fallback_ops', 1), ('independent_cleanup', False)):
            case = evidence('stock-h3-v1/results')
            case['stock_03'][name] = value
            with self.assertRaises(ValueError):
                s._stock(case)

    def test_containment_and_clock_domains(self):
        guest = evidence('turn84-v1/parallel-arm')
        h3 = evidence('mixed84-v1/mixed')
        h3['https_pc_envelope_ns'][1] = h3['first_last_smb_sink_ns'][1]+1
        with self.assertRaises(ValueError):
            s._mixed(h3, guest)
        h3 = evidence('mixed84-v1/mixed')
        guest['cases'][0]['tls_start_ns'] = -1
        with self.assertRaises(ValueError):
            s._mixed(h3, guest)

    def test_unrelated_dashboard(self):
        block = evidence('f1111-sd1-v1/block01')
        block['dashboard']['requests'][0]['get_ordinal'] = 2
        with self.assertRaises(ValueError):
            s._dashboard(evidence('finalists-v1/validation'), block)
