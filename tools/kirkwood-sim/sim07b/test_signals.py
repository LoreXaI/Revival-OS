# SPDX-License-Identifier: GPL-3.0-or-later
import json
import unittest

from .signals import _score, _trials, report


def stream(*rates):
    t = 0
    out = []
    for per_mib in rates:
        for _ in range(4):
            t += per_mib
            out.append(t)
    return out


class Signals(unittest.TestCase):
    def test_strictly_prior(self):
        positive = next(_trials(stream(100, 100, 110, 125)))
        negative = next(_trials(stream(100, 100, 110, 124)))
        self.assertEqual((1240, 1740, True, False, True), positive)
        self.assertEqual((1240, 1736, True, False, False), negative)
        self.assertFalse(next(_trials(stream(100, 100, 109, 125)))[2])

    def test_no_onset_credit_for_ongoing_slowdown(self):
        score = _score(list(_trials(stream(100, 100, 125, 140, 90))))
        self.assertEqual(score['warning'], score['persistence'])
        self.assertEqual(score['warning'], dict(tp=1, fp=1, tn=0, fn=0))
        self.assertEqual(sum(score['onset'].values()), 0)
        self.assertIsNone(score['onset_hit_target_ns_min_mid_max'])

    def test_clock_and_size(self):
        for x in ([0]*16, list(range(15)), list(range(17)), list(range(15))+[3]):
            with self.assertRaises(ValueError):
                list(_trials(x))

    def test_physical_replay(self):
        r = json.loads(json.dumps(report()))
        self.assertFalse(r['fit_allowed'])
        self.assertEqual(len(r['per_flow']), 16)
        self.assertEqual(len(r['profiles']), 8)
        self.assertEqual(r['coverage']['94_flows'], 88)
        pool = r['descriptive_pool']
        self.assertEqual(pool['n'], 592)
        self.assertEqual(pool['warning'], dict(tp=48, fp=111, fn=14, tn=419))
        self.assertEqual(pool['onset'], dict(tp=16, fp=79, fn=14, tn=419))
        self.assertEqual(r['skip_first_8_MiB']['onset']['tp'], 4)
        self.assertEqual(r['profiles']['256-solo-tx-free']['onset']['fp'], 63)
        for group in r['profiles'].values():
            self.assertEqual(sum(group['warning'].values()), group['n'])
            self.assertEqual(group['n'] - sum(group['onset'].values()),
                             group['persistence']['tp'] + group['persistence']['fp'])
