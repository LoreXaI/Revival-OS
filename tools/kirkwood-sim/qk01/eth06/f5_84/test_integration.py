# SPDX-License-Identifier: GPL-3.0-or-later
"""Composition with synthetic test receipts. Never a physical session."""
import json
import unittest

from . import core, ethernet, freeze, project
from .__main__ import ROOT
from .validation import HISTORICAL


class Integration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cpu = core.report(ROOT)
        cls.expected = freeze.predict(ethernet.forecast(), cls.cpu['f1'], {'fixture': True})
        cls.windows = json.loads((ROOT/'repeats-v1/blocks.json').read_bytes())[0]['windows']

    def test_reference(self):
        self.assertEqual(self.cpu['idle']['busy_pct'], 9.09)
        for side in ['tx', 'rx']:
            data = self.cpu['free_84a'][side]
            self.assertGreater(data['estimates']['independent_MiB_s'], data['actual_MiB_s'])
            self.assertLess(abs(data['error_pct']['shared_core_MiB_s']), 7)
        with self.assertRaises(ValueError):
            core.ticks([0]*8)

    def test_phase(self):
        self.assertEqual(project.sampling(24736), dict(selected=256, saved=256, skipped=24480, lost=0))
        self.assertEqual(project.sampling(24832)['lost'], 0)
        self.assertEqual(project.sampling(24833)['lost'], 1)

    def test_historical(self):
        for key, filename in zip(HISTORICAL, ['f5-score-v1/observations', 'rx-score-v1/projection',
                'turn83-v1/dual-h3', 'turn83-v1/dual-h3', 'turn84-v1/ladder-84',
                'turn84-v1/plateau-84a', 'turn84-v1/admission-84b', 'turn84-v1/qd84'], strict=True):
            self.assertIn(HISTORICAL[key], (ROOT/(filename+'.json')).read_text())

    def test_synthetic_validation(self):
        raw = freeze.pack(self.expected)
        plan = self.expected['validation']
        sample = plan['sessions'][1]
        cases = []
        bank = dict(schema='t0-h3-v4', bank=0, ifindex=2, source='physical', stride=97,
                    seen=100, saved=2, lost=0, irq_entries=123,
                    totals=dict(polls=100, repoll=1, forced=0, drop=0, map_head_fail=0,
                                map_frag_fail=0, map_tso_fail=0, refill_fail=0, xmit=500, busy=1,
                                segments=1000, descriptors=3000, tx_desc=12, rx_desc=1500))
        for spec in sample['cases']:
            name = spec['id']
            arm = 'C' if name.endswith('single') else 'B'
            row = next(r for r in self.windows if r['arm']==arm and name.startswith(r['direction'].lower()))
            out = project.project(name, row, bank, 2)
            v = out['values']
            if name.startswith('tx'):
                self.assertEqual((v['tx_skb'], v['tx_desc']), (499, 3000))
            self.assertEqual(v.keys(), spec['metrics'].keys())
            cases.append(dict(id=name, status='complete', values=v,
                              missing_reason={k:'no isolated edge' for k in v if v[k] is None}))
            for changes in (dict(bank=1), dict(lost=1), dict(source='ring_source')):
                with self.assertRaises(ValueError):
                    project.project(name, row, dict(bank, **changes), 2)
        receipt = dict(schema='eth06-t0-observations-v1', forecast_sha256=freeze.digest(raw),
                       freeze_commit='e'*40, profile_sha256=plan['profile_sha256'],
                       sessions=[dict(parent=sample['parent'], boot_sha256='a'*64,
                                      receipt_sha256='b'*64, cases=cases)])
        def run(body=raw, seen=None):
            return freeze.review(body, freeze.digest(raw), 'e'*40, receipt, seen)
        result = run()
        self.assertEqual(len(result['pending']), 2)
        self.assertEqual(result['sessions'][0]['metrics']['ipv4_ratio']['missing'], 2)
        with self.assertRaises(ValueError):
            run(raw+b' ')
        with self.assertRaises(ValueError):
            run(seen=result['seen'])
