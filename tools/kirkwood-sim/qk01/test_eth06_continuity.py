# SPDX-License-Identifier: GPL-3.0-or-later
import unittest
from pathlib import Path

from eth06.nic.dual import parse
from eth06.sustained.continuity import contrast, gaps


class Continuity(unittest.TestCase):
    def test_reference(self):
        r = contrast(Path(__file__).resolve().parents[1]/'examples/k5')
        self.assertEqual((sum(r['matched'].values()), r['unmatched']), (35, 57))
        self.assertEqual([(x['atomic_ns'], x['timed_ns']) for x in r['reversals']],
                         [(96960, -82800)])

    def test_location(self):
        rows = [[0, 500000000, 1], [500000000, 500000010, 2],
                [500000010, 1000000010, 4], [1000000010, 1000000020, 5]]
        self.assertTrue(gaps(rows, 5, 2)['regular_including_start'])
        rows[1][2] = 3
        self.assertFalse(gaps(rows, 5, 2)['regular_including_start'])
        with self.assertRaises(ValueError):
            gaps(rows[:-1], 5, 2)

    def test_dual(self):
        lines = ['DUAL_ISOLATED']
        i = 0
        for rate in (0, 2, 4):
            for lanes in (1, 2):
                for bits in range(1 << lanes):
                    for first in range(lanes):
                        i += 1
                        for lane in range(lanes):
                            lines.append(f'FLOW {i} {lanes} {bits} {rate} {first} {lane} 1 11 8')
        lines.extend(['DUAL_RETURNED', 'NS_PCI_EXIT=0'])
        self.assertEqual(sum(bool(x['simultaneous_ns']) for x in parse(lines)), 24)
        for bad in (lines[:-1], lines + lines[1:2], lines[:1] + lines[2:],
                    lines[:1] + ['FLOW 1'] + lines[2:],
                    [s.replace(' 11 8', ' 3 8') for s in lines]):
            with self.assertRaises(ValueError):
                parse(bad)
