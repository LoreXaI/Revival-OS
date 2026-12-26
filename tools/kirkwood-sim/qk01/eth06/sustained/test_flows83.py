# SPDX-License-Identifier: GPL-3.0-or-later
import io
from pathlib import Path
import unittest

from . import MIB
from .flows83 import export, rows

BASE = Path(__file__).resolve().parents[5] / 'wiki/docs/testing/evidence/eth06'


class FlowExport(unittest.TestCase):
    def test_same_csv(self):
        out = io.StringIO()
        export(BASE/'turn83-v1', out)
        self.assertEqual(out.getvalue().encode(), (BASE/'flows83-v1/flows.csv').read_bytes())

    def test_scopes_and_directions(self):
        data = list(rows(BASE/'turn83-v1'))
        self.assertEqual(len({r['flow_id'] for r in data}), 22)
        self.assertEqual(sum(r['size_B'] for r in data), 416*MIB)
        paired = [r for r in data if r['pair_ge0_ge1']]
        self.assertEqual(len(paired), 16)
        self.assertEqual(sum(r['retrans'] for r in paired), 27)
        self.assertEqual(sum(r['nas_direction'] == 'rx' for r in paired), 8)
        self.assertTrue(all(bool(r['overlap_ns']) == bool(r['pair_ge0_ge1']) for r in data))
        self.assertEqual(sum(r['rto'] for r in data), 0)
        for port, mib, count in [('ge0', 96, 22), ('ge1', 112, 24)]:
            for role in ('tx', 'rx'):
                part = [r for r in data if r['nas_port'] == port and r['nas_direction'] == role]
                self.assertEqual(sum(r['size_B'] for r in part), mib*MIB)
                n = count if role == 'rx' else 0
                self.assertEqual(sum(r['retrans'] for r in part), n)
                self.assertEqual(sum(r['retrans_B'] for r in part), 376*n)
                self.assertEqual(sum(r['dsack'] for r in part), n)
