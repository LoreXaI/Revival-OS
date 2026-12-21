# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline replay of the four W03 virtual windows."""
from contextlib import redirect_stdout
import gzip
import io
import json
from pathlib import Path
import unittest

from eth06.qk_tcp import verify_edge as edge

ROOT = Path(__file__).resolve().parents[3] / 'wiki/docs/testing/evidence/eth06/qk-window-v2'


class Edge(unittest.TestCase):
    def test_release(self):
        sample = json.loads(gzip.decompress((ROOT/'window.json.gz').read_bytes()))
        with redirect_stdout(io.StringIO()):
            result = edge.review(ROOT/'plan.json', sample)
        self.assertEqual(result, json.loads((ROOT/'summary.json').read_text()))
        sample['c']['link']['plan_sha256'] = edge.base.PLAN
        with redirect_stdout(io.StringIO()), self.assertRaises(ValueError):
            edge.review(ROOT/'plan.json', sample)

    def test_no_first_read_or_open_space(self):
        hit = dict(ack_B=31856, space_after_B=0)
        miss = dict(hit, space_after_B=128)
        self.assertEqual(edge.count([hit] + [hit]*7 + [miss, None], 31856), 7)
        self.assertEqual(edge.count([miss] + [hit]*9, 31856), 9)

    def test_first_interior_only(self):
        cut = dict(end_B=62136, size_B=1320, space_after_B=0)
        row = dict(short_segments=[cut, dict(cut, end_B=63584)], direct_tcp_B=123016)
        self.assertEqual(edge.edge(row, 31728)['ack_B'], 30408)
        row['direct_tcp_B'] = 62136
        self.assertIsNone(edge.edge(row, 31728))

    def test_mixed_and_controls(self):
        common = dict(fixed=8, floor=8)
        f = dict(fixed=8, floor=0)
        g = dict(fixed=0, floor=8)
        for arm, expected in [(f, 'fixed'), (g, 'floor'), (dict(fixed=7, floor=2), 'mixed')]:
            self.assertEqual(edge.verdict([common, arm, common, common]), expected)
        self.assertEqual(edge.verdict([common, f, g, common]), 'mixed')
