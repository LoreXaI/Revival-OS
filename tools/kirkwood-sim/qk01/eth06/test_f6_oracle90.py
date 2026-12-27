# SPDX-License-Identifier: GPL-3.0-or-later
"""Tiny cost tables for the ETH-06 static versus hindsight reducer."""

import unittest

from . import f6_oracle90 as oracle


def block(price, changes, active=(0, 1)):
    flows = [('NFSv3', 'rx') if p in active else None for p in (0, 1)]
    keys = [k for k in oracle.KEYS if all(p in active or k.split('/')[p]=='000' for p in (0, 1))]
    rows = {k:dict(cost=[100, 25, 30, 500] + [10, 11]*len(active)) for k in keys}
    for key, (cpu, extra_gap) in changes.items():
        rows[key]['cost'][0] = cpu
        rows[key]['cost'][-1] += extra_gap
    return dict(case=[flows, 32, 0, price, 0, False, 0, 18, True], rows=rows)


class Oracle(unittest.TestCase):
    def test_hidden_price(self):
        rows = [block('benefit', {'111/111':(60,0)}), block('adverse', {'111/111':(110,0)})]
        result = oracle._study(rows)
        best = result['napi_11']['joint']['cpu']
        self.assertEqual((best['static'],best['static_ns'],best['ideal_ns']), ('111/111',170,160))
        self.assertEqual((best['gain_ns'],best['price_blind_gain_ns']), (10,0))
        self.assertEqual((best['median_ns'],best['p95_ns'],best['max_ns']), (5,10,10))
        self.assertEqual(result['napi_00']['joint']['cpu']['gain_ns'], 0)
        self.assertEqual(result['napi_11']['tx_00']['cpu']['gain_ns'], 0)
        self.assertEqual(result['napi_11']['tx_11']['cpu']['gain_ns'], 10)

    def test_matched_reference_and_continuity(self):
        # TX adds 2 us. Within that stratum R1 adds only another 1 us.
        a = block('benefit', {'100/101':(100,2000), '110/101':(50,3000)})
        b = block('neutral', {'100/101':(100,2000), '110/101':(80,0)})
        result = oracle._study([a,b])
        fixed = result['napi_11']['tx_01']
        self.assertEqual(fixed['strict']['static'], '100/101')
        self.assertEqual(fixed['strict']['ideal_ns'], 180)
        self.assertEqual(fixed['slack_1us']['static'], '110/101')
        self.assertEqual(result['napi_11']['joint']['slack_1us']['ideal_ns'], 180)
        self.assertEqual(len(result['r1_edges']), 64)
        pair = result['r1_edges']['100/101->110/101']
        self.assertEqual((pair['gain'],pair['safe_gain'],pair['sum_ns']), (2,1,70))

    def test_single_active_port(self):
        ge1 = block('neutral', {'000/111':(79,0)}, active=(1,))
        summary = oracle._study([ge1], active=(1,))
        self.assertNotIn('r1_edges', summary)
        self.assertEqual(summary['napi_1']['tx_1']['strict']['control'], '000/101')
        self.assertEqual(summary['napi_1']['joint']['strict']['static'], '000/111')

    def test_frozen_inputs(self):
        with self.assertRaisesRegex(ValueError,'counts'):
            oracle.reduce([],[],[])
        with self.assertRaisesRegex(ValueError,'drift'):
            oracle.reduce([{}]*364,[{}]*364,[{}]*60)
