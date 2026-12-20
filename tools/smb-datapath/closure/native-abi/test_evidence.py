# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic coverage checks. Never export these rows as physical data."""
import csv
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import evidence as e


class Evidence(unittest.TestCase):
    def setUp(self):
        fixture = TemporaryDirectory()
        self.addCleanup(fixture.cleanup)
        self.file = Path(fixture.name)/"sample.csv"
        self.row = ["marvell",32768,8388688,0,257,257,8388752,8388704,32768,8388688,
                    8388688,32768,32768,144,96,6,514,514,514,516,32800,1,2,1]

    def submit(self, rows, lengths=(8388608,)):
        with self.file.open("w") as f:
            csv.writer(f).writerows(rows)
        return e.verify_get(self.file, 32768, lengths)

    def test_tail_and_full(self):
        small = ["small",32768,65616,0]+17*[0]+[1,2,1]
        rows = self.submit([self.row, small], [8388608,65536])
        self.assertEqual(len(rows),2)
        with self.assertRaises(ValueError):
            self.submit([self.row, small])

    def test_coverage(self):
        for rows in ([], [self.row]*2):
            with self.assertRaises(ValueError):
                self.submit(rows)
        for field in e.FIELDS[:-1]:
            row = self.row.copy()
            i = e.FIELDS.index(field)
            row[i] = "fixture" if i == 0 else (1 if row[i] == 0 else 0)
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.submit([row])


if __name__ == "__main__":
    unittest.main()
