# SPDX-License-Identifier: GPL-2.0
"""Synthetic decisions and digest-bound SMART-FINAL-01 regressions."""
import subprocess
import unittest

from . import smart_final as sf


class SMART(unittest.TestCase):
    def test_guest_profiles(self):
        results = sf.profiles()
        self.assertEqual(len(results), 17)
        hit = results['hit']
        self.assertEqual((hit['builtin']['compiled'], hit['trial']['compiled']), (502, 7))
        self.assertEqual((hit['builtin']['executed'], hit['trial']['executed']), (502, 3))
        for mode in ('torn', 'corrupt', 'replace', 'cold', 'firmware', 'generic', 'unknown', 'override'):
            self.assertEqual(results[mode]['trial'], results[mode]['builtin'], mode)
        for mode in ('checksum', 'io'):
            self.assertEqual((results[mode]['rc'], results[mode]['d0']), (4, 1))
        for mode in ('power', 'stop-0', 'stop-1', 'stop-2'):
            self.assertEqual((results[mode]['cdb'], results[mode]['d0']), (1, 0))

    def test_bad_evidence(self):
        with self.assertRaises(ValueError):
            sf.checked(b'unpinned', sf.PROFILES)
        with self.assertRaises(ValueError):
            sf.ata(full=-1)
        with self.assertRaises(ValueError):
            sf.windows({'broken': dict(passive=[2,2], polls=[1,1], renewed=[1,1],
                                       total=[14,14], d0=[1,1])})

    def test_disks(self):
        cases = sf.scenarios()
        for role in (0, 1):
            self.assertEqual(cases['standby_both'][role]['state'], 'standby')
            self.assertEqual(cases['quiet_both'][role]['state'], 'quiet')
            self.assertEqual(cases['check'][role]['state'], 'raid')
            for kind in ('short', 'long'):
                pair = cases[f'{kind}_{role}']
                self.assertEqual([x['host_quiet'] for x in pair], [True, True])
                self.assertEqual(pair[role]['state'], 'internal')
                self.assertEqual(pair[1-role]['state'], 'standby')
            self.assertEqual(cases[f'overlap_{role}'][role]['active'], ['raid', 'internal', 'host'])
        for case in ('checksum', 'timeout', 'device_change', 'expired'):
            self.assertEqual(cases[case][0]['state'], 'unknown')

    def test_published_inputs(self):
        for rev in (sf.REV, sf.sched.REV):
            if subprocess.call(['git','cat-file','-e',rev], cwd=sf.HERE):
                self.skipTest(f'missing historical object {rev}')
        data = sf.replay()
        arm, real = data['arm926_synthetic'], data['physical_h3']
        self.assertEqual(arm['sf_warm_full']['builtin']['cpu_ms'], 120)
        self.assertEqual(arm['sf_warm_full']['installed']['cpu_ms'], 30)
        for group in arm['sf_warm_full'].values():
            self.assertEqual(sf.cost_ms(group)['tasks'], 1)
        self.assertEqual(real['boundary_ms']['smart_acquisition_ticks'], 550)
        self.assertEqual([e['fan_request'] for e in real['transition']], ['full', 'medium'])
        self.assertIsNone(real['long']['smart_cpu_ms_per_attempt'])
        simulation = data['simulated']
        self.assertEqual(simulation['dashboard_extra_ata'], 0)
        self.assertFalse(simulation['timeout']['reissue_after_uncertain_delivery'])
        windows = simulation['windows']
        self.assertEqual(windows['30-steady-C120']['success_path'], dict(
            E5=129, EC=9, D0=9, DA=9, D1=9, D5_error=6, D5_selftest=6))
        self.assertGreater(windows['30-stop14-C120']['thermal_expired_s'][0], 0)
        self.assertEqual(windows['30-steady-C120']['oldest_s'][1], 238)
        self.assertEqual(windows['30-steady-C120']['reused'], [3,3])
        self.assertEqual(windows['30-steady-C120']['total'], [177,177])
        self.assertIsNone(windows['32-steady-C210']['success_path'])
