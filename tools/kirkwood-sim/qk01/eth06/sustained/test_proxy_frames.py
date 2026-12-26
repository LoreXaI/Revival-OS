# SPDX-License-Identifier: GPL-3.0-or-later
import unittest
from .proxy_frames import intervals, summarize, SHAPE


class Frames(unittest.TestCase):
    def setUp(self):
        self.row=dict(frames=[[size+80,a,b] for size,a,b in
                      zip(SHAPE,[5,12,25,32,45,52,59],[12,14,32,34,52,54,60])],
                      sink=[13,15,33,35,53,55,61],duration_ns=62)

    def test_partition(self):
        v=intervals(self.row)
        self.assertEqual(v['pump_ns'],[7,2,7,2,7,2,1])
        self.assertEqual(v['wait_for_frame_ns'],[5,0,11,0,11,0,5])
        self.assertEqual(v['proxy_margin_ns'],16)
        self.assertEqual(v['sink_minus_end_by_rank_ns'],[1]*7)
        self.assertEqual(summarize([self.row])['both_positive'],1)

    def test_preserve_permutation(self):
        frames=self.row['frames']
        frames[-1][0],frames[-2][0]=frames[-2][0],frames[-1][0]
        self.assertFalse(intervals(self.row)['short_tail'])

    def test_invalid(self):
        f=self.row['frames']
        for frames in (f[:-1], [[0,5,12]]+f[1:], [[f[0][0],5,13]]+f[1:]):
            with self.assertRaises(ValueError):
                intervals(dict(self.row,frames=frames))
