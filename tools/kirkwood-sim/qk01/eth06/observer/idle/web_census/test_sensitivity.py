# SPDX-License-Identifier: GPL-3.0-or-later
import unittest

from sensitivity import estimate


class TestProjection(unittest.TestCase):
    def test_baseline_and_frequency(self):
        sim = {'profiles': {'standby': {'guest_share_pct': {'web': 20, 'tls': 30}}}}
        bench = {'variants': {'base': {'cpu_ticks': [40], 'processes': [36]},
                              'fast': {'cpu_ticks': [20], 'processes': [24]}}}
        x = estimate({'cpu_pct': 20}, sim, bench)
        rows = {(r['variant'], r['sleep_s']): r for r in x['scenarios'] if r['assumed_share'] == .5}
        self.assertFalse(x['fit_allowed'])
        self.assertEqual(rows['base', 2]['cpu_ms_s'], 100)
        self.assertEqual(rows['base', 2]['saving_vs_base_2s_ms_s'], 0)
        self.assertLess(rows['fast', 2]['cycle_s'], rows['base', 2]['cycle_s'])
        self.assertGreater(rows['fast', 2]['cpu_ms_s'], 50)
        self.assertEqual(rows['fast', 1]['cpu_ms_s'], 100)
        self.assertFalse(rows['fast', 5]['preserves_sleep_limit'])


if __name__ == '__main__':
    unittest.main()
