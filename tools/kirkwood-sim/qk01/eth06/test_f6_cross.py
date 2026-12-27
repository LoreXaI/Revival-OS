# SPDX-License-Identifier: GPL-3.0-or-later
import json
import unittest

from . import f6_cross as c


class Cross(unittest.TestCase):
    def test_exact_join_and_shared_counter(self):
        report = c.run()
        self.assertEqual(json.dumps(report, allow_nan=False), json.dumps(c.run(), allow_nan=False))
        self.assertFalse(report['fit_allowed'] or report['promotion'])
        by_id = report['physical_84a']['windows']
        rx = by_id['rx_dual']
        self.assertEqual(len(by_id), 6)
        self.assertEqual(rx['segments'], 372705)
        self.assertEqual(rx['softnet']['processed'], 124793-94349)
        self.assertIsNone(rx['softnet']['segments_per_ipv4_skb'])
        self.assertIsNone(rx['global_ticks_100Hz'])
        self.assertIsNone(by_id['tx_dual']['softnet'])
        self.assertEqual(by_id['rx_ge1']['global_ticks_100Hz']['busy'], 406)
        self.assertLess(rx['overlap_ns'], rx['body_ns'])
        self.assertAlmostEqual(rx['sensitivity_ns_for_one_core_point']['per_processed']
                               * 30444, rx['body_ns']/100)
        self.assertEqual(report['physical_84a']['same_total_bytes']['rx']
                         ['concurrent_minus_sequential_endpoint_cpu_ns'], 61645290)
        self.assertEqual(by_id['tx_dual']['endpoint_cpu_ns'], 743915705 + 1192348545)

    def test_no_alias_or_failed_join(self):
        source = c._load(c.SOFTNET)
        first = next(x for x in source if x['session'] == 'plateau-84a')
        with self.assertRaises(ValueError):
            c.softnet(source+[first])
        # Preserve the total while attributing one segment to the wrong NIC.
        first['flows'][0]['data_segs_in'] += 1
        first['flows'][1]['data_segs_in'] -= 1
        with self.assertRaisesRegex(ValueError, 'different TCP observation'):
            c.network(c._load(c.PLATEAU), source)

    def test_gro_preserves_rx_work(self):
        separated = c.rx_work(368, 368)
        combined = c.rx_work(368, 40)
        self.assertEqual(separated, dict(combined, groups=368))
        self.assertEqual(combined['metadata_zeroed_B'], 368*180)
        self.assertEqual(combined['map_B'], 368*1536)
        for args in ((1, 2), (0, 0), (1, True)):
            with self.assertRaises(ValueError):
                c.rx_work(*args)

    def test_copy_and_socket_units(self):
        service = c.services_work(c._load(c.HOST), c._load(c.MIXED))
        self.assertEqual(len(service['conditional_shapes']), 2*len(c.CAPS))
        self.assertIsNone(service['cpu_overlap_ns'])
        self.assertEqual(service['physical_84c']['https_envelope_pc_ns'], 2082553807)
        self.assertEqual(c.gather(c.MIB)['direct_gather_B'], 6017984)
        self.assertEqual(c.gather(8*c.MIB)['bypassed_B'], 50521072)
        for row in service['conditional_shapes']:
            self.assertEqual(row['stock_gather_B'], row['direct_gather_B']+row['bypassed_B'])
            self.assertEqual(row['stock_calls']-row['message_calls'],
                             2*(row['stock_accept']-row['message_accept']))
        for cap, size in ((c.MIB, c.MIB+1024), (c.MIB, c.MIB-1), (c.MIB-1, 2*c.MIB)):
            with self.assertRaises(ValueError):
                c.gather(cap, size)

    def test_physical_envelope_and_host_counts_checked(self):
        host = c._load(c.HOST)
        mixed = c._load(c.MIXED)
        host['arms']['socket']['host_gather'] -= 1
        with self.assertRaises(ValueError):
            c.services_work(host, mixed)
        mixed['https_pc_envelope_ns'][1] += 1_000_000_000
        with self.assertRaises(ValueError):
            c.services_work(c._load(c.HOST), mixed)
