# SPDX-License-Identifier: GPL-2.0-or-later
"""Validate the public replay and reject mixed treatments and clocks."""
from pathlib import Path
import unittest

from eth06.observer import finalists as f

EVIDENCE = Path(f.__file__).resolve().parents[5]/'wiki/docs/testing/evidence'


class Finalists(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = f.replay(EVIDENCE)

    def test_worker_validation_only(self):
        r = self.result
        self.assertEqual((r['new_samples'], r['frozen_rows']), (0, 9216))
        self.assertFalse(r['fit_allowed'])
        for key in ('score', 'promotion', 'global_decision'):
            self.assertIsNone(r[key])
        x = r['worker_scale_checks']
        self.assertEqual(set(x), {'stock_minus_direct', 'direct_minus_both'})
        self.assertEqual(x['stock_minus_direct']['central']['worker_assumption_ns'], 105065447)
        reuse = x['direct_minus_both']
        self.assertEqual([reuse[k]['worker_assumption_ns'] for k in ('null', 'central', 'high')],
                         [0, 16640000, 66560000])
        self.assertEqual(reuse['central']['observed_minus_assumption_ms_get'], 19.693333)
        self.assertEqual(reuse['high']['observed_minus_assumption_ms_get'], -30.226667)

    def test_interruption_and_gross_reference(self):
        r = self.result['reuse_on_direct']
        self.assertEqual(r['parent'], 'interrupted')
        self.assertIsNone(r['confirmatory_verdict'])
        self.assertEqual(r['mem02_stock_gross_cpu_ns'], 46162980)
        self.assertEqual(r['original_then_supplement_ms_get'], [40/3, 178/3])
        self.assertEqual(r['worker_saving_ms_get']['cumulative'], 218/6)

    def test_f3_is_on_stock(self):
        web = self.result['cgi_on_stock']
        self.assertEqual(web['samba'], 'stock')
        self.assertEqual(sum(v < 0 for v in web['candidate_minus_stock_ms']), 4)
        self.assertIsNone(web['cgi_cpu_ns'])
        rate = web['secondary_pair_deltas']['throughput_mib_s']
        self.assertLess(rate[0]*rate[1], 0)
        profile = self.result['profile_identity']
        self.assertEqual(profile['commit'][:8], '486acd44')
        self.assertIsNone(profile['fan_sensors']['cpu_ns'])
        for k in ('joint_prediction', 'combined_v1_arm', 'joint_measurement'):
            self.assertIsNone(profile[k])

    def test_web_invalid_inputs(self):
        for key, value in [('variant', 'both'), ('pair', 2), ('https', [])]:
            _, files = f.bundle(EVIDENCE/'eth06', 'web-f3-v1', f.WEB)
            files['observations.json'][0][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                f.web(files)

    def test_wrong_multiplicity(self):
        with self.assertRaises(ValueError):
            f.frozen(EVIDENCE/'eth06/combined-v1', 105065447, 846)


if __name__ == '__main__':
    unittest.main()
