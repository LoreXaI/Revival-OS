# SPDX-License-Identifier: GPL-3.0-or-later
import unittest
from .path import K, M, UNIT, child_bios, choose, prefix_required, replay_layout, windows


class PathTests(unittest.TestCase):
    def test_phase(self):
        marks, grants=windows()
        self.assertEqual((len(marks),marks[0]//K,marks[-1]//K),(496,16640,270080))
        self.assertEqual((grants[0][0]//K,grants[-1][1]//K),(16768,270720))
        self.assertEqual(windows(0)[0][0]//K,16512)
        self.assertFalse(windows(useful=16640*K)[1])
        self.assertFalse(windows(useful=16768*K,eof=1024*M+16768*K)[1])

    def test_chain(self):
        self.assertEqual(list(child_bios(UNIT-128*K,512*K)),
                         [(UNIT-128*K,128*K),(UNIT,384*K)])
        self.assertEqual(prefix_required([512]),512)
        self.assertEqual(prefix_required([256,256]),512)
        self.assertEqual(prefix_required([384,128]),384)
        self.assertEqual(prefix_required([128]*4),384)

    def test_native(self):
        self.assertEqual(replay_layout()['by_disk_KiB'],[270720,0])
        self.assertEqual(replay_layout()['md'],631)
        self.assertEqual(replay_layout(phase=128*K)['md'],627)
        self.assertEqual(replay_layout(17*M-256*K)['switches'],1)
        self.assertEqual(replay_layout(17*M-256*K)['grants_both_pending'],1)
        # Discontinuity between grants with both idle, first minimum wins.
        self.assertEqual(replay_layout(16768*K)['switches'],0)

    def test_failfast_path(self):
        # Both hypothetical HDDs readable, no exclusions. Same member, different flag.
        self.assertEqual(choose(100,[100,0],[90,0],[1,0]),(0,False))
        self.assertEqual(choose(100,[0,0],[90,0],[0,0]),(0,True))
        self.assertEqual(choose(100,[0,0],[0,100],[0,1]),(1,True))
        self.assertEqual(choose(100,[0,0],[11,90],[1,2]),(1,True))
