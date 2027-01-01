# SPDX-License-Identifier: GPL-2.0
"""OPT-04 regressions. Offline git objects required only for the full replay."""
import copy
import json
import subprocess
import sys
import unittest

from . import replay


class ReplayTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = json.loads((replay.HERE/'extract.json').read_bytes())
        cls.windows = cls.report['windows']

    def test_from_git(self):
        for rev in (replay.REV, replay.OLD):
            if subprocess.call(['git','cat-file','-e',rev],cwd=replay.HERE,stderr=subprocess.DEVNULL):
                self.skipTest('candidate git object unavailable: ' + rev)
        subprocess.run([sys.executable,'-IB',str(replay.HERE/'replay.py'),'--verify'], check=True,
                       stdout=subprocess.PIPE)

    def test_partitions(self):
        for window in self.windows.values():
            for sample in window['samplers']:
                for key in ('tasks','residual_ns'):
                    self.assertEqual(sum(r[key] for r in sample['policy_parts'].values()),
                                     sample['groups']['policy'][key])
                for i,p in enumerate(sample['probes']):
                    self.assertEqual(sum(p[k]['residual_ns'] for k in ('main','helper','watchdog')),
                                     sample['groups'][f'probe_{i}']['residual_ns'])
            for pair in window['cached_pairs']:
                self.assertEqual(sum(v['residual_ns'] for v in pair['parts'].values()),pair['residual_ns'])
                self.assertEqual(pair['parts']['keep_cat_readlink']['tasks'],4)
        with self.assertRaises(ValueError):
            replay.partition({'all':[1,2], 'twice':[1]}, [1,2])
        with self.assertRaises(ValueError):
            replay.partition({'some':[1]},[1,2])

    def test_probe_timing(self):
        for i in range(2):
            rows = self.windows[f'idle{i}']['samplers'][0]['probes']
            self.assertEqual(len(rows),2)
            for p in rows:
                m = p['main']
                self.assertFalse(m['open_tasks'])
                self.assertEqual(p['watchdog']['open_tasks'],i)
                self.assertEqual(m['current_ns']+m['before_first_run_ns']+m['runnable_ns']+
                                 sum(m['switched_out_ns'].values()),m['observed_ns'])
                self.assertEqual(m['extra_tick_ns'],None)
                self.assertEqual(m['through_switch_state2_residual_ns']+m['after_switch_state2_residual_ns'],
                                 m['residual_ns'])
                self.assertLess(m['switched_out_ns']['2'],61_000)
        partial = self.windows['event01']['samplers'][0]
        self.assertEqual(len(partial['probes']),1)
        self.assertTrue(partial['probes'][0]['main']['open_tasks'])
        self.assertEqual(sum(partial['rx_ready_residual_ns'].values()),357284590)
        self.assertEqual(partial['rx_ready_residual_ns']['policy'],303479840)

    def test_h3_not_fitted(self):
        close = self.report['reference_h3']['closed']
        self.assertEqual((close['busy'],close['ticks'],close['births']),(692,12045,1099))
        changed = copy.deepcopy(self.windows)
        changed.pop('event01')
        self.assertEqual(replay.sensitivity(changed),self.report['sensitivity'])
        changed['idle0']['samplers'][0]['probes'][0]['main']['open_tasks']=1
        with self.assertRaises(ValueError):
            replay.sensitivity(changed)
        with self.assertRaises(ValueError):
            replay.h3({'final':{'closed':{}, 'p1':'different'}})


if __name__ == '__main__':
    unittest.main()
