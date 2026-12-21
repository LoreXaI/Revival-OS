# SPDX-License-Identifier: GPL-3.0-or-later
"""The old and new captures are unpaired, and only standby is comparable."""
from pathlib import Path
import json
from unittest import TestCase

from .idle_e08 import compare


class BaselineTest(TestCase):
    def setUp(self):
        root = Path(__file__).resolve().parents[6] / 'wiki/docs/testing/evidence/eth06'
        self.new = json.loads((root / 'fix-v1/idle.json').read_bytes())
        self.old = json.loads((root / 'observer-v2/ordinary.json').read_bytes())
        self.guest = json.loads((root / 'sata-v1/prices.json').read_bytes())

    def replay(self):
        return compare(self.new, self.old, self.guest)

    def test_scopes(self):
        data = self.replay()
        self.assertEqual(data['descriptive_difference'] is not None, self.new['profile']=='standby')
        self.assertEqual(data['standby_guest_phases']['stock']['target'], [222,129])
        for k in ('paired','timing_eligible','fit_allowed'):
            self.assertFalse(data[k])

    def test_different_power(self):
        self.new['profile'] = 'spinning'
        result = self.replay()
        self.assertIsNone(result['descriptive_difference'])
        self.assertNotIn('reference', result['standby_guest_phases'])

    def test_eligibility(self):
        self.new['fit_allowed'] = True
        with self.assertRaises(ValueError):
            self.replay()

    def test_bad_marker(self):
        self.new['cases']['ord-1'][2]['hi'] += 10**9
        with self.assertRaises(ValueError):
            self.replay()
