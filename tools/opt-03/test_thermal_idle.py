# SPDX-License-Identifier: GPL-2.0
"""Known observations, edge cases and negative controls for the thermal replay."""
import json
import unittest

import thermal_idle as t


class Thermal(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.windows = t.replay()['windows']
        cls.packed = json.loads((t.EVIDENCE / next(iter(t.PINS))).read_bytes())['traces'][0]

    def test_idle_only(self):
        for i, births, closed, current, residual in (
                (0, 125, 3, 1061562945, 1060751325), (1, 147, 4, 1183489645, 1182233230)):
            w = self.windows[f'idle{i}']
            self.assertEqual((w['descendants'], w['closed_intervals']), (births, closed))
            self.assertEqual((w['total']['current_ns'], w['total']['residual_ns']), (current, residual))
            self.assertIsNone(w['total']['extra_tick_ns'])
            self.assertIsNone(w['cycles'][-1]['interval'])
            self.assertGreater(w['cycles'][-1]['open_tasks'], 0)
            self.assertEqual(sum(a['duration_ns'] for a in w['edges']) +
                             sum(c['interval']['duration_ns'] for c in w['cycles'][:-1]),
                             w['capture_ns'])

    def test_two_distinct_boundaries(self):
        first, second = [self.windows[k] for k in ('idle0', 'idle1')]
        left, right = [next(b for c in w['cycles'] for b in c['branches']
                            if b['hypothesis'] == 'async') for w in (first, second)]
        self.assertEqual(left['shape'], right['shape'])
        self.assertEqual([x['tasks'] for x in left['children']], [1, 1, 1, 1, 46, 3, 3])
        self.assertEqual((left['open_tasks'], right['open_tasks']), (0, 2))
        self.assertEqual([c['births'] for c in first['cycles']], [12, 79, 12, 22])
        self.assertEqual([c['births'] for c in second['cycles']], [22, 12, 22, 22, 69])

    def test_transfer_boundaries(self):
        w = self.windows['event01']
        self.assertEqual(w['closed_intervals'], 0)
        self.assertEqual(w['rx_async']['slow_gaps'], 46)
        self.assertEqual(w['rx']['slow_gaps'], 50)
        self.assertLess(w['rx']['current_ns'], w['total']['current_ns'])
        self.assertEqual(w['rx']['rx_ready_residual_ns'], 482071550)
        self.assertEqual(self.windows['cadence01'], {'role': 'unobserved'})
        for name in ('cadence04', 'pulse50001', 'reopen30001'):
            w = self.windows[name]
            self.assertGreater(w['total']['extra_tick_ns'], 0)
            self.assertNotIn('rx_async', w)
            self.assertEqual(w['closed_intervals'], 0)

    def test_cohort_interleaving(self):
        children = {0: [1, 2], 1: [3, 5], 2: [4]}
        self.assertEqual(t.grouped(children, 1), [1, 3, 5])
        self.assertEqual(t.signature(children, 2), [1, 0])

    def test_vector_tick_union(self):
        value = t.sums([(10, 80)], [(15, 30), (40, 50)], [(20, 45), (75, 120)])
        self.assertEqual(value, dict(current_ns=70, residual_ns=30, vector_ns=25, extra_tick_ns=15))

    def test_invalid_shape(self):
        for shapes in ([t.OPENING]+[[0]]*6, [t.OPENING]+[[0]]*4+[[7]]+[[0]]*2+[t.POLL]):
            with self.assertRaises(ValueError):
                t.pattern(shapes)

    def test_ambiguous_role(self):
        with self.assertRaises(ValueError):
            t.reduce_trace(dict(self.packed, tasks=dict(self.packed['tasks'],
                                                        other=self.packed['tasks']['thermal'])))

    def test_wrong_profile(self):
        with self.assertRaises(ValueError):
            t.reduce_trace(self.packed, {})

    def test_digest(self):
        with self.assertRaises(ValueError):
            t.reduce_trace(dict(self.packed, sha256='0'*64))


if __name__ == '__main__':
    unittest.main()
