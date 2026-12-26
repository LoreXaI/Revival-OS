# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic data only. No observation from a physical holdout is read."""
from copy import deepcopy
import unittest

from eth06.f5_84.validation import HISTORICAL, score, validate_plan


PINS = dict(forecast_sha256='a'*64, freeze_commit='e'*40)


def fixture():
    plan = dict(schema='eth06-t0-plan-v1', profile_sha256='d'*64,
                units=dict(irq='IRQ/MiB', time='ms'), sessions=[])
    observed = dict(schema='eth06-t0-observations-v1', profile_sha256=plan['profile_sha256'],
                    sessions=[], **PINS)
    for i, (role, suffix) in enumerate((('calibration', 'cal'), ('validation', 'val'),
                                        ('reserve', 'res'))):
        parent = 'eth06-t0-85-' + suffix
        cases = [
            dict(id='tx', metrics=dict(irq=dict(point=1.5, baseline=3.0, low=1, high=2),
                                       time=dict(point=4, baseline=5))),
            dict(id='rx', metrics=dict(irq=dict(point=3, baseline=1, low=2, high=4))),
        ]
        rows = [
            dict(id='rx', status='complete', values=dict(irq=0), missing_reason={}),
            dict(id='tx', status='complete', values=dict(irq=2.0, time=None),
                 missing_reason=dict(time='unobservable')),
        ]
        plan['sessions'].append(dict(parent=parent, split=role, cases=cases))
        observed['sessions'].append(dict(parent=parent, boot_sha256=str(i)*64,
                                         receipt_sha256=str(i+4)*64, cases=rows))
    return plan, observed


class Validation(unittest.TestCase):
    def setUp(self):
        self.plan, self.obs = fixture()
        self.block = self.obs['sessions'][0]

    def test_paired_errors_missing_and_intervals(self):
        self.obs['sessions'] = [self.block]
        report = score(self.plan, self.obs, **PINS)
        self.assertFalse(report['fit_allowed'] or report['promotion'])
        self.assertEqual(report['pending'], ['eth06-t0-85-val', 'eth06-t0-85-res'])
        session, = report['sessions']
        tx, rx = session['cases']
        self.assertEqual(tx['metrics']['irq']['point'],
                         dict(signed=-0.5, absolute=0.5, relative_pct=-25))
        self.assertEqual(tx['metrics']['irq']['gain_abs'], 0.5)
        self.assertIsNone(rx['metrics']['irq']['baseline']['relative_pct'])
        irq = session['metrics']['irq']
        self.assertEqual(irq['interval_coverage'], 0.5)
        self.assertEqual(irq['point']['mae'], 1.75)
        self.assertEqual(irq['baseline']['mae'], 1)
        self.assertEqual(irq['point']['signed_sd'], 1.75)
        self.assertEqual((irq['point']['relative_n'], irq['point']['mape_pct']), (1, 25))
        self.assertEqual((irq['point']['inversions'], irq['baseline']['inversions']), (1, 0))
        time = session['metrics']['time']
        self.assertEqual((time['observed'], time['missing'], time['failed']), (0, 1, 0))
        self.assertIsNone(time['point']['mae'])
        self.assertIsNone(time['interval_coverage'])
        self.assertEqual(tx['metrics']['time']['missing_reason'], 'unobservable')

    def test_failure_is_counted_and_spent(self):
        self.block['cases'] = [dict(id='tx', status='interrupted', reason='storage'),
                               dict(id='rx', status='unstarted', reason='stopped')]
        self.obs['sessions'][1]['cases'][0] = dict(id='rx', status='invalid', reason='digest')
        report = score(self.plan, self.obs, **PINS)
        a, b, c = [s['metrics']['irq'] for s in report['sessions']]
        self.assertEqual((a['observed'], a['failed'], a['missing']), (0, 2, 0))
        self.assertEqual((a['coverage'], b['coverage'], c['coverage']), (0, 0.5, 1))
        self.assertIsNone(b['point']['signed_sd'])
        self.assertEqual(report['pending'], [])
        self.assertRaises(ValueError, validate_plan, self.plan, seen=report['seen'])

    def test_consecutive_reviews_keep_boot_receipt_and_parent_spent(self):
        seen = None
        for block in self.obs['sessions']:
            sample = dict(self.obs, sessions=[block])
            report = score(self.plan, sample, seen=seen, **PINS)
            seen = report['seen']
            for key, items in seen.items():
                with self.subTest(key=key):
                    ledger = dict(parents=[], boots=[], receipts=[])
                    ledger[key] = items
                    self.assertRaises(ValueError, score, self.plan, sample, seen=ledger, **PINS)
        self.assertEqual(report['pending'], [])
        self.assertEqual(report['seen'], score(self.plan, self.obs, **PINS)['seen'])

    def test_reject_duplicate_mother_or_reused_boot_or_receipt(self):
        for key in ('parent', 'boot_sha256', 'receipt_sha256'):
            obs = deepcopy(self.obs)
            obs['sessions'][1][key] = self.block[key]
            self.assertRaises(ValueError, score, self.plan, obs, **PINS)

    def test_reject_spent_archives_even_under_a_new_name(self):
        for source, receipt in HISTORICAL.items():
            with self.subTest(source=source):
                self.block['receipt_sha256'] = receipt
                self.assertRaisesRegex(ValueError, 'historical receipt',
                                       score, self.plan, self.obs, **PINS)

    def test_reject_relabel_and_wrong_binding(self):
        for key in ('forecast_sha256', 'freeze_commit', 'profile_sha256', 'schema'):
            self.assertRaises(ValueError, score, self.plan, dict(self.obs, **{key: 'b'*len(self.obs[key])}),
                              **PINS)
        for old in ('ETH06-F4-R', 'eth06-f5-r1', 'eth06-f5-rx-r2', 'eth06-t0-85-val'):
            plan = deepcopy(self.plan)
            plan['sessions'][0]['parent'] = old
            self.assertRaises(ValueError, validate_plan, plan)
        for old in ('ETH06-F4-R-01', 'eth06-f5-r1-01', 'eth06-f5-rx-r2-01'):
            plan = deepcopy(self.plan)
            plan['sessions'][0]['cases'][0]['id'] = old
            self.assertRaises(ValueError, validate_plan, plan)
        self.plan['sessions'].pop()
        self.assertRaises(ValueError, validate_plan, self.plan)

    def test_reject_incomplete_and_hidden_values(self):
        rows = self.block['cases']
        tx = rows[1]
        for cases in (rows[:1], rows*2, [rows[0], dict(tx, status='invalid', reason='digest')],
                      [rows[0], dict(tx, missing_reason={})],
                      [rows[0], dict(tx, values=dict(irq=1, time=None, extra=0))]):
            self.block['cases'] = cases
            self.assertRaises(ValueError, score, self.plan, self.obs, **PINS)

    def test_reject_bad_numbers_units_and_ranges(self):
        for value in (True, '1.2', -2, float('nan'), float('inf')):
            self.block['cases'][0]['values']['irq'] = value
            self.assertRaises(ValueError, score, self.plan, self.obs, **PINS)
        for change in (dict(point=False), dict(low=2), dict(high=None)):
            plan = deepcopy(self.plan)
            plan['sessions'][0]['cases'][0]['metrics']['irq'].update(change)
            self.assertRaises(ValueError, validate_plan, plan)
        del self.plan['units']['time']
        self.assertRaises(ValueError, validate_plan, self.plan)
