# SPDX-License-Identifier: GPL-3.0-or-later
"""Regression tests on the sealed pre-combination evidence only."""
from pathlib import Path
from statistics import median
import unittest

from eth06.observer import finalists_forecast as model


BASE = Path(model.__file__).resolve().parents[5]/'wiki/docs/testing/evidence'


class Forecast(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = model.replay(BASE)
        cls.primary = cls.out['scenarios']['central']['F1111']

    def test_domain(self):
        self.assertFalse(self.out['fit_allowed'])
        self.assertIsNone(self.out['promotion'])
        self.assertEqual(self.out['target'], 'F1111')
        self.assertEqual(self.out['profile_identity']['commit'][:8], '486acd44')
        for scenario in self.out['scenarios'].values():
            self.assertEqual(len(scenario), 12)
            self.assertNotIn('F0111', scenario)
            self.assertNotIn('1111', scenario)
            for block in scenario.values():
                self.assertEqual(len(block['sessions']), 6)
        for args in [('central', '1111', 1), ('central', 'F0111', 1),
                     ('central', 'F1111', 6), ('new', 'F1111', 0)]:
            with self.assertRaises(ValueError):
                model.trial(None, *args)

    def test_conservation(self):
        for scenario in self.out['scenarios'].values():
            for block in scenario.values():
                for x in block['sessions']:
                    self.assertLessEqual(x['global_busy_ms'], x['global_window_ms'])
                    self.assertGreater(x['global_window_ms'], x['elapsed_ms'])
                    self.assertAlmostEqual(sum(x['cpu_ms'].values()), x['global_busy_ms'])
                    self.assertAlmostEqual(x['cpu_ms']['worker'], 5*x['worker_ms_per_get'])
                    self.assertEqual(len(x['get_ms']), 5)
                    for duration, sinks in zip(x['get_ms'], x['sink_intervals_ms'], strict=True):
                        self.assertEqual(len(sinks), 7)
                        self.assertGreater(min(sinks), 0)
                        self.assertAlmostEqual(sum(sinks), duration)
                    self.assertAlmostEqual(x['elapsed_ms'], x['get_start_ms'][-1]+x['get_ms'][-1])
                    self.assertAlmostEqual(245000/x['elapsed_ms'], x['throughput_mib_s'], places=5)
                    self.assertGreater(x['active_mib_s'], x['throughput_mib_s'])

    def test_absolute_worker_and_pooled_https(self):
        rows = self.primary['sessions']
        self.assertEqual([x['worker_ms_per_get'] for x in rows],
                         [1780, 1764, 1784, 1736, 1784, 1732])
        self.assertTrue(all(x['https_get'] == [[1], [4]] for x in rows))
        latency = [v for x in rows for v in x['https_ms']]
        self.assertEqual(len(latency), 12)
        self.assertAlmostEqual(self.primary['summary']['https_ms']['median'], median(latency), places=5)
        with self.assertRaises(ValueError):
            model.summarize(rows[:-1])

    def test_thermal_ablation_and_pressure(self):
        c = self.out['scenarios']['central']
        for left, right, heavy in zip(self.primary['sessions'], c['F1110']['sessions'],
                                      self.out['scenarios']['pressure']['F1111']['sessions'], strict=True):
            self.assertEqual(left['worker_ms_per_get'], right['worker_ms_per_get'])
            self.assertEqual(left['worker_ms_per_get'], heavy['worker_ms_per_get'])
            self.assertGreater(heavy['cpu_ms']['pressure'], 0)
            for x, short, full in [(left, 12, 22), (right, 15, 31)]:
                cycles = x['periodic']['thermal']
                self.assertGreaterEqual(cycles, x['thermal_checks'])
                expected = short*cycles+(full-short)*x['thermal_checks']
                # Last job can be clipped by the outer accounting boundary.
                self.assertLessEqual(x['cpu_ms']['thermal'], expected)
                self.assertGreaterEqual(x['cpu_ms']['thermal'], expected-full)
                # All released tasks count even when the last job is clipped.
                counts = x['periodic']
                other = sum(counts.get(k, 0)*n for k,n in [('auto_web', 36), ('supervisor', 69),
                                                            ('storage', 110), ('cron', 144)])
                self.assertEqual(x['global_tasks'], expected+other+6)
        low = self.out['scenarios']['low']
        self.assertEqual([r['cpu_ms']['thermal'] for r in low['F1111']['sessions']], [0]*6)

    def test_interactions_and_inversions(self):
        effects = self.out['contrasts']['central']
        change = effects['reuse_on_direct']
        self.assertGreater(change['throughput_mib_s']['negative'], 0)
        self.assertGreater(change['throughput_mib_s']['positive'], 0)
        self.assertLess(change['worker_ms_per_get']['max'], 0)
        cross = effects['cgi_x_D_no_fan']
        self.assertEqual(cross['worker_ms_per_get']['max'], 0)
        self.assertNotEqual(cross['throughput_mib_s']['mean'], 0)
