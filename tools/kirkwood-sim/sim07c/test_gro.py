# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic clocks and coverage. The archive comparison lives in the replay."""

import unittest
from hashlib import sha256
from pathlib import Path

from . import gro as g


class GroTest(unittest.TestCase):
    def test_plan_and_window(self):
        plan = (
            Path(g.__file__)
            .with_name("GRO.md")
            .read_bytes()
            .split(b"\n## Risultati")[0]
        )
        self.assertEqual(sha256(plan).hexdigest(), g.PLAN)
        self.assertEqual(g.peak([0, 5, 10, 15], 10), 3)
        self.assertEqual(g.peak([0, 5, 10, 15], 9), 2)
        self.assertEqual(g.peak([i * g.FRAME for i in range(90)], 100000), 9)

    def test_no_assumed_size(self):
        for k in (3, 7, 15, 16, 19, 27):
            dt = ([1000] * (k - 1) + [100000]) * 30
            lim = g.split(dt)
            self.assertEqual(lim, 10000)
            self.assertEqual(g.cluster(dt, lim)[1], (k, 2 * k))
            scores = g.acf(dt)
            self.assertEqual(scores.index(max(scores)) + 1, k)
        self.assertRaises(ValueError, g.split, [1] * 10)
        self.assertRaises(ValueError, g.acf, [3] * 100)

    def test_byte_order(self):
        row = {"dt": [10] * 724, "changes": [[724, 724 * g.MSS, 360]]}
        ref = {"first_to_last_ns": 7240, "longest_silence_ns": 10}
        ts, spans = g.decode_row(row, ref)
        self.assertEqual((len(ts), spans[-1][1]), (725, g.SIZE))
        self.assertRaises(ValueError, g.decode_row, dict(row, changes=[]), ref)
        self.assertRaises(ValueError, g.decode_row, dict(row, dt=[10] * 723), ref)
        self.assertRaises(
            ValueError,
            g.decode_row,
            dict(row, changes=[[0, 1, g.MSS]] + row["changes"]),
            ref,
        )

    def test_hole_inside_group(self):
        (h,) = g.gaps(
            [(0, 2), (4, 6), (6, 8), (2, 4)], [0, 1, 2, 100], [(0, 3), (3, 4)]
        )
        self.assertEqual(h["reveal_group"], [1, 3, 2])
        self.assertEqual((h["size_B"], h["before_ns"], h["complete_ns"]), (2, 1, 99))
