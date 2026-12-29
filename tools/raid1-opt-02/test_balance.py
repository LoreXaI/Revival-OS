# SPDX-License-Identifier: GPL-2.0-or-later
import unittest

import balance


def series(n, admitted):
    def parent(j):
        s = [0]*17
        s[:3] = [4*j, 12*j, 2048*j]
        s[8] = j % 2
        return s
    return dict(variant="LDMIA-R-U", timing_eligible=admitted,
                frames=[dict(t=i, end=i+0.1, irq=i*8, done_KiB=i*1024,
                             stat=[parent(i), parent(i)]) for i in range(n)])


class Balance(unittest.TestCase):
    def test_prefix(self):
        rows = list(balance.records(series(7, False)))
        self.assertEqual(len(rows), 14)
        self.assertTrue(all(not r['timing_eligible'] for r in rows))
        self.assertEqual([r['inflight_end'] for r in rows[:12:2]], [1,0,1,0,1,0])
        self.assertEqual(rows[0]['both_inputs_MiB'], 32)
        self.assertEqual(rows[0]['inputs_MiB'], 16)

    def test_residual_not_a_correction(self):
        src = series(9, True)
        src['frames'][2]['stat'][1][1] += 1
        rows = list(balance.records(src))
        self.assertEqual([r['residue_sectors'] for r in rows[3:7:2]], [-128,128])
        self.assertEqual(rows[-1]['residue_sectors'], 0)

    def test_reject(self):
        for src in [series(7, True), series(9, False), series(1, False)]:
            with self.assertRaises(ValueError):
                balance.replay(src)
