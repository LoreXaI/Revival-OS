# SPDX-License-Identifier: GPL-3.0-or-later
import json
from pathlib import Path
import unittest

import idle_cpu as idle

DATA = Path(__file__).resolve().parents[2] / 'wiki/docs/testing/evidence/opt-03/cpu-v1'
RAW = (DATA / 'samples.json').read_bytes()


def example():
    data = json.loads(RAW)
    for k, view in enumerate(('closed', 'overview')):
        edges = [dict(uptime_cs=1000+15000*k+3000*i, processes=i+5*k,
                      cpu=[(5*k+i)*100, 0, 0, (5*k+i)*2800, (5*k+i)*100, 0, 0, 0])
                 for i in range(5)]
        data['ordinary'][('closed', 'open')[k]] = dict(
            view=view, edges=edges, operator_confirmed=True, guards_ok=True,
            block_io_zero=True, standby=True)
    return data


class IdleTest(unittest.TestCase):
    def test_exact(self):
        text = idle.render(RAW)
        self.assertEqual(text.encode(), (DATA / 'report.json').read_bytes())
        out = json.loads(text)
        self.assertFalse(out['causal_comparison'])
        self.assertEqual(out['ordinary_windows'], 0)
        self.assertEqual(out['ordinary'], dict(open=None, closed=None))
        self.assertEqual(out['p4_derived_closed']['busy_ticks'], 2727)
        self.assertEqual(out['p4_derived_closed']['busy_pct'], 9.09)
        row = out['c96_open']
        self.assertEqual(row['busy_pct'], 10.157026)
        self.assertEqual(sum(r['tasks'] for r in row['intervals']), 2376)
        self.assertNotEqual(row['busy_pct'], sum(r['busy_pct'] for r in row['intervals'])/5)

    def test_future(self):
        data = example()
        out = idle.replay(data)
        self.assertEqual(out['ordinary_windows'], 2)
        for w in out['ordinary'].values():
            self.assertEqual(w['total_ticks'], 12000)
            self.assertEqual(w['busy_ticks'], 400)
            self.assertEqual(w['iowait_pct'], 3.333333)
            self.assertEqual(len(w['intervals']), 4)
        data['ordinary']['closed'] = None
        self.assertEqual(idle.replay(data)['ordinary_windows'], 1)
        self.assertIsNone(idle.replay(data)['ordinary']['closed'])

    def test_reject(self):
        cases = [('cpu_order', []), ('c96_open.edges.1.processes', 1),
                 ('p4_derived_closed.edges.1.cpu.0', 42004), ('ordinary.closed', {}),
                 ('ordinary.open.guards_ok', 1), ('ordinary.closed.operator_confirmed', False),
                 ('ordinary.open.standby', False), ('ordinary.open.block_io_zero', None),
                 ('ordinary.closed.view', 'overview'), ('ordinary.open.extra', 'x'),
                 ('ordinary.closed.edges', []), ('ordinary.closed.edges.3.uptime_cs', 7000),
                 ('ordinary.open.edges.2.cpu.4', False), ('ordinary.closed.edges.4.cpu', [0]*10),
                 ('ordinary.closed.edges.4.cpu.0', 9999), ('ordinary.open.edges.0.cpu.0', -1),
                 ('ordinary.open.edges.2.processes', 4.0), ('ordinary.open.edges.1.pid', 123)]
        for path, replacement in cases:
            with self.subTest(path=path), self.assertRaises(ValueError):
                root = data = example()
                *keys, field = path.split('.')
                for k in keys:
                    data = data[int(k) if k.isdecimal() else k]
                data[int(field) if field.isdecimal() else field] = replacement
                idle.replay(root)
        with self.assertRaises(ValueError):
            idle.render(RAW.replace(b'"ordinary":', b'"ordinary":null,"ordinary":'))


if __name__ == '__main__':
    unittest.main()
