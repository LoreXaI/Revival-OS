# SPDX-License-Identifier: GPL-3.0-or-later
"""Controls from DIAG-V3 guest and H3 native stop archive."""
import json
from pathlib import Path
import unittest

from sim09.readahead import Growth, MIB, evaluate, renew, stream


class TestSelective(unittest.TestCase):
    def test_guest_full_and_interrupted(self):
        for step, grants in ((128, 40), (256, 20)):
            self.assertEqual(stream(step, 4096, 40*MIB)['grants'], 0)
            self.assertEqual(stream(step, 4128, 40*MIB)['grants'], 0)
            self.assertEqual(stream(step, 4144, 40*MIB)['grants'], 1)
            row = stream(step, 36*MIB, 40*MIB)
            self.assertEqual(row['first_page'], 4128)
            self.assertEqual(row['grants'], grants)
            self.assertEqual(row, stream(step, 36*MIB, 40*MIB, other=True))

    def test_horizon(self):
        for eof, n in ((10240, 47), (10176, 47), (10175, 46), (8191, 0)):
            row = stream(128, eof, eof)
            self.assertEqual(row['grants'], n)
            self.assertEqual(row['tail_kib'], 0)
        self.assertEqual(stream(128, 32*MIB, 64*MIB, seek=8*MIB)['grants'], 0)

    def test_noneligible_resets(self):
        for kw in (dict(gap=-1), dict(gap=33), dict(req=33), dict(expected=False),
                   dict(size=8), dict(nominal=8), dict(tail=16), dict(random=True)):
            p = Growth(128)
            for i in range(32, 4128, 32):
                self.assertFalse(p.grant(i, 10240))
            self.assertFalse(p.grant(4128, 10240, **kw))
            self.assertFalse(p.grant(4160, 10240))
            self.assertEqual(p.begin, 4160)

    def test_bdi_conflict_latches(self):
        p = Growth(128)
        self.assertFalse(p.grant(32, 10240, bdi=256))
        for i in range(64, 5000, 32):
            self.assertFalse(p.grant(i, 10240))
        self.assertTrue(p.conflict)

    def test_cap_escapes(self):
        self.assertEqual(renew(0, 16), 0)
        self.assertEqual(renew(32, 8, nominal=8), 8)
        self.assertEqual(renew(32, 16, nominal=8), 16)
        self.assertEqual(renew(32, 64), 64)
        self.assertEqual(renew(32, 256, io_pages=128), 256)
        self.assertEqual(renew(64, 16), 64)

    def test_native_is_separate(self):
        d = Path(__file__).resolve().parents[3] / 'wiki/docs/testing/evidence/h3-timing/v1'
        data = {k:json.loads((d/f'{k}.json').read_text()) for k in ('profile','storage')}
        result = evaluate(data)
        self.assertEqual(result['bdi1024']['pause_sync_calls_by_mib'],
                         {'2': [512, 256, 32], '8': [2048, 1792, 1568]})
        self.assertEqual(result['bdi128']['arms_kib']['512']['second_wait_us'],
                         [4250, 2167])
        self.assertEqual([x[-1] for x in result['native_stop_only']],
                         [192, 192, 192, 960, 1984, 1984, 960, 192])
        self.assertEqual([x['tail_kib'][2] for x in result['bdi128']['arms_kib'].values()],
                         [192, 576, 1088])
        data['profile']['fit_allowed'] = True
        with self.assertRaises(ValueError):
            evaluate(data)
