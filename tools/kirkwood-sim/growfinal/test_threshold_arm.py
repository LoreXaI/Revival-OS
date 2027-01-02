# SPDX-License-Identifier: GPL-3.0-or-later
"""Public comparisons of GROW threshold constants without private images."""
import json
from pathlib import Path
import unittest

from .threshold_arm import BASE, check_change, threshold


# E256 snippets, excluding unrelated occurrences of 4096 and 128.
GATE = """/* Require 128 full gaps. */
if (credit < 4096) {
    WRITE_ONCE(ra->grow_pages, credit + 32);
}
if (credit == 4096) {
    WRITE_ONCE(ra->grow_pages, 4128);
}
if (credit == 4128 && ra->start == index &&
    ra->size == 32 && ra->async_size == 32)
    ra->start = index + 32;
"""


class ThresholdArm(unittest.TestCase):
    def test_only_constants(self):
        for n in range(8,129):
            check_change(GATE, threshold(GATE,n), n)
        self.assertEqual(GATE, threshold(GATE,128))
        for n in (7,129,True,8.0):
            with self.assertRaises(ValueError):
                threshold(GATE,n)

    def test_unrelated_change(self):
        s = threshold(GATE,8)
        for bad in (s+'\n', s.replace('async_size == 32','async_size == 64'),
                    s.replace('credit == 288','credit == 4128')):
            with self.assertRaises(ValueError):
                check_change(GATE,bad,8)

    def test_archived_delta(self):
        def read(topic,name):
            return json.loads((BASE/topic/'v1'/name).read_bytes())
        e = read('grow-final-01','arm.json')['E256']
        m = read('grow-final-02','m1.json')
        self.assertEqual(e['ref'],m['ref'])
        self.assertEqual(e['patch'],(Path(__file__).parent/'patches/E256.patch').read_text())
        for line in threshold(GATE,8).splitlines():
            if ('credit' in line and 'credit +' not in line) or '288' in line:
                self.assertIn(line.strip(),m['patch'])
