# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic schema examples. No observations from the target system."""
from copy import deepcopy
from pathlib import Path
import unittest

from . import finalists_compare as c
from . import finalists_forecast as model


def sample():
    ms = 1_000_000
    rows = []
    for i in range(1, 7):
        rows.append(dict(index=i, manifest_sha256=str(i)*64,
                         checks=dict.fromkeys(c.ADMISSION, True), payload_bytes=[49 << 20]*5,
                         get_ns=[4000*ms]*5, get_start_ns=[4100*ms*j for j in range(5)],
                         elapsed_ns=20400*ms, sink_intervals_ns=[[500*ms]*7 for _ in range(5)],
                         https_ns=[500*ms, 320*ms], https_start_ns=[151*ms, 15155*ms],
                         worker_ticks=900, worker_first_ticks=188, ticks_per_s=100,
                         global_busy_ticks=1700, global_tasks=751,
                         global_window_ns=[23100*ms, 23300*ms], thermal_checks=4,
                         available_kib=[450000, 449800], worker_rss_after_kib=13300))
    return dict(schema=c.PROFILE, p1_sha256=c.IMAGE, lot_sha256='a'*64, sessions=rows,
                protocol=dict(https='/api/telemetry', http='1.1', tls='1.3',
                              due_ms=[150, 15150], storage='standby', fixture='RAM',
                              web='native-c', socket='per-message', read_mib=[8]*6 + [1],
                              internal_kib=120, guard='R3'),
                native_sha256=c.NATIVE, listener_sha256=c.LISTENER)


class Compare(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.forecast = model.replay(Path(__file__).resolve().parents[5]/'wiki/docs/testing/evidence')

    def test_denominators(self):
        r = c.physical(sample())[0]
        self.assertAlmostEqual(r['throughput_mib_s'], 245/20.4)
        self.assertEqual(r['active_mib_s'], 245/20)
        self.assertEqual(r['worker_ms_per_get'], 1800)
        self.assertEqual(r['worker_steady_ms_per_get'], 1780)
        self.assertEqual(r['global_window_ms'], 23200)
        self.assertEqual(r['available_delta_kib'], -200)
        self.assertEqual(r['https_get'], [[1], [4]])
        self.assertEqual(r['skew_ms'], [1, 5])

    def test_error_and_order(self):
        e = c.error([1, 2], [2, 1], [[1, 2], [4, 5]])
        self.assertEqual((e['sorted_mae'], e['signed'], e['central_hits']), (0, 0, 2))
        self.assertEqual(e['mean_scenario_range'], [1.5, 4.5])
        self.assertIsNone(c.error([0], [1], [[0]])['relative_pct'])
        self.assertEqual(c.ordering(-2, -1), 'same')
        r = c.evaluate(self.forecast, sample())
        self.assertEqual(r['errors']['get_ms']['n'], 30)
        self.assertEqual(r['errors']['https_ms']['n'], 12)
        self.assertEqual(r['errors']['sink_intervals_ms']['n'], 210)
        self.assertEqual(len(r['rankings']), 24)
        self.assertEqual(r['rankings']['first_get_ms_minus_steady_get_ms']['status'], 'tie')
        self.assertEqual(r['rankings']['https_first_ms_minus_https_next_ms']['status'], 'inverted')
        self.assertIsNone(r['variant_ranking'])
        self.assertFalse(r['fit_allowed'])

    def test_availability(self):
        b = sample()
        r = b['sessions'][1]
        r.update(available_kib=None, global_window_ns=None, global_busy_ticks=None,
                 global_tasks=None, thermal_checks=None, worker_first_ticks=None)
        r['https_start_ns'][1] = 21_000_000_000
        out = c.evaluate(self.forecast, b)
        self.assertEqual(out['overlap'][1]['observed'][1], [])
        for k in ('available_delta_kib', 'global_busy_ms', 'thermal_checks', 'worker_first_ms'):
            self.assertEqual(out['errors'][k], dict(unavailable_sessions=[2]))

    def test_wrong_arms_and_partial(self):
        for key in ('listener_sha256', 'p1_sha256', 'native_sha256', 'lot_sha256'):
            with self.assertRaises(ValueError):
                c.physical(dict(sample(), **{key: '0'*64}))
        b = sample()
        b['sessions'].pop()
        with self.assertRaises(ValueError):
            c.physical(b)
        for check in c.ADMISSION:
            b = sample()
            b['sessions'][0]['checks'][check] = False
            with self.assertRaises(ValueError):
                c.physical(b)

    def test_clock_and_identity(self):
        for key, wrong in [('manifest_sha256', '2'*64), ('payload_bytes', [1]*5),
                           ('ticks_per_s', True), ('worker_ticks', 0), ('worker_first_ticks', 910),
                           ('get_start_ns', [0]*5), ('elapsed_ns', 18_000_000_000),
                           ('available_kib', [0, float('nan')]), ('global_window_ns', [2, 1]),
                           ('https_ns', [1]*3), ('sink_intervals_ns', [[10**9]*7]*5)]:
            b = sample()
            b['sessions'][0][key] = wrong
            with self.assertRaises(ValueError):
                c.physical(b)

    def test_forecast_drift(self):
        for key, wrong in [('target', '1111'), ('primary', 'low'), ('fit_allowed', True)]:
            with self.assertRaises(ValueError):
                c.evaluate(dict(self.forecast, **{key: wrong}), sample())
        f = deepcopy(self.forecast)
        f['scenarios']['pressure']['F1111']['sessions'][0]['global_tasks'] = float('inf')
        with self.assertRaises(ValueError):
            c.evaluate(f, sample())


if __name__ == '__main__':
    unittest.main()
