# SPDX-License-Identifier: GPL-3.0-or-later
import json
import unittest

from .episodes import _prefixes, report


class Episodes(unittest.TestCase):
    def test_paired_only(self):
        r = json.loads(json.dumps(report()))
        hist = r['historical']
        self.assertEqual((209, 85, 77, 34, 43), tuple(hist[k] for k in
            ('gets','sockets','paired','both','neither')))
        self.assertEqual(len(r['strata']), 27)
        self.assertEqual(sum(v['retx'] for v in r['strata'].values()), 5972)
        self.assertEqual(r['strata_with_both_states'], 5)
        self.assertEqual(hist['rto_coverage'], 77)

    def test_distinct_clocks(self):
        r = report()
        b2, on = r['direct'][1], r['direct'][3]
        self.assertEqual((b2['retx'], b2['max_read']), (526, 42))
        self.assertEqual(r['b2']['b2_tcp_samples'], 2)
        self.assertEqual(sum(b2['phases'].values()), 307428864)
        self.assertEqual((on['retx'], on['max_read']), (30, 30))
        obs=r['igb']
        self.assertEqual(obs['read'], 47)
        self.assertEqual(sum(obs['holes_B']), 30*1448)
        self.assertEqual(obs['duration_ns'], 2681479)
        self.assertEqual(obs['prefix_controls']['max_events_100us']['others_at_least'], 48)

    def test_prefix_stops_before_future_data(self):
        boundary=11*65536
        reads=[dict(range_B=(0, 1 << 20))]
        events=[dict(ns=t, payload_B=100, seq=start, end=start+100)
                for t,start in [(1,boundary-200),(2,boundary-100),(3,boundary)]]
        self.assertEqual(_prefixes(events, reads), _prefixes(events[:2], reads))
        self.assertEqual(_prefixes(events, reads)[0]['max_events_100us'], 2)
