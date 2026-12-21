# SPDX-License-Identifier: GPL-3.0-or-later
"""The forecast is scored on positions and space, not just sizes."""
import gzip
import io
import json
from pathlib import Path
import unittest
from contextlib import redirect_stdout

from eth06.qk_tcp import verify_credit as v

ROOT = Path(__file__).resolve().parents[3] / 'wiki/docs/testing/evidence/eth06/qk-window-v3'


class Credit(unittest.TestCase):
    def test_release(self):
        sample = json.loads(gzip.decompress((ROOT/'window.json.gz').read_bytes()))
        with redirect_stdout(io.StringIO()):
            result = v.review(ROOT/'plan.json', sample)
        self.assertEqual(result, json.loads((ROOT/'summary.json').read_text()))
        self.assertEqual([x['matched'] for x in result['runs']], [9]*4)
        for key in ('always_advance', 'never_advance'):
            self.assertEqual(sum(r[key] for r in result['runs']), 18)
        sample['b']['link']['runner_sha256'] = '0'*64
        with redirect_stdout(io.StringIO()), self.assertRaises(ValueError):
            v.review(ROOT/'plan.json', sample)

    def test_credit_threshold(self):
        for k in (8, 10, 13, 15, 17):
            split = (2*k+1)*v.MSS
            a, b = v.predict(split-1), v.predict(split+1)
            self.assertEqual(a['goal_segments'], b['goal_segments'])
            self.assertEqual(a['expected_end_B'], split-1+2*k*v.MSS)
            self.assertEqual(b['expected_end_B'], split+1)
            with self.assertRaises(ValueError):
                v.predict(split)

    def test_absence_space_and_first_read(self):
        hit = dict(end_B=39224, space_after_B=37648)
        miss = dict(hit, space_after_B=0)
        self.assertEqual(v.score([hit]*8+[None,miss],39224)['matched'], 7)
        with self.assertRaises(ValueError):
            v.score([hit]*9,39224)
