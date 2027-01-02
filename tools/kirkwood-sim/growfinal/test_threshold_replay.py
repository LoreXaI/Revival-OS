# SPDX-License-Identifier: GPL-3.0-or-later
import hashlib
import json
from pathlib import Path
import unittest

from .model import Engine, run, scale, design
from .threshold_replay import report, MODES, ideal, replay

PROOF = Path(__file__).resolve().parents[3]/'wiki/docs/testing/evidence/grow-threshold-01/v1'


class ThresholdReplay(unittest.TestCase):
    def test_guest(self):
        data = report(json.loads((PROOF/'guest.json').read_bytes()))
        self.assertEqual(data, json.loads((PROOF/'replay.json').read_bytes()))
        for cells in data['clock'].values():
            for mode in MODES[1:]:
                v = cells[mode]
                self.assertAlmostEqual(sum(v['effects'][:3]), v['vs_G512'][0], places=4)
                self.assertAlmostEqual(sum(v['threshold_only_interaction'][:2]), v['vs_M16'][0], places=4)
        for rows in data['guest'].values():
            for row in rows.values():
                lo, hi = row['useful_wide_pct_bounds']
                self.assertTrue(0 <= lo <= hi <= 100)

    def test_align(self):
        engine = Engine()
        scales = scale()
        for mode in MODES:
            tail = 32 if mode == 'G512' else 64
            trace = ideal(mode, tail)
            for rpc in (2, 4):
                opts = design(scales, rpc, 2, 2, 0, 16, 200, first=trace[0][0][0]//16)
                a = replay(trace, tail, opts)
                b = run(engine, [(8, tail//16)], [opts])[:, 0, 0]
                self.assertAlmostEqual(a[0], b[0], places=5)
                self.assertEqual(a[2:4], list(b[-2:]))

    def test_delivery(self):
        build = json.loads((PROOF/'build.json').read_bytes())
        patch = Path(__file__).with_name('patches')/'M2.patch'
        self.assertEqual(hashlib.sha256(patch.read_bytes()).hexdigest(), build['patch'])
        self.assertEqual(build['G512'], build['return'])
        self.assertEqual(build['G512']['modules'], build['M2']['modules'])
        obj = json.loads((PROOF/'arm.json').read_bytes())['modes']['M2']['phase']
        self.assertEqual(obj['binary'], build['M2']['o']['sha256'])
