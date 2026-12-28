import json
import unittest
from itertools import product

from .__main__ import PUBLIC
from .measure import association, decode
from .score import peaks, report, score


class Evidence(unittest.TestCase):
    def test_bounds_crossings(self):
        for edges in [[(0, 4), (4, 7)], [(1, 2), (4, 8)], []]:
            for lo, hi in [(-3, 4), (2, 2), (-2, -1)]:
                times = [0, 1, 1, 3, 7, 10]
                counts = [
                    sum(a <= t + offset < b for t, (a, b) in product(times, edges))
                    for offset in range(lo, hi + 1)
                ]
                self.assertEqual(
                    association(edges, times, lo, hi)[2:], [min(counts), max(counts)]
                )

    def test_no_empty_abi(self):
        for raw in [b"", bytes(64), bytes(128)]:
            with self.assertRaises(ValueError):
                decode(raw, False, 32)

    def test_peak_groups(self):
        gaps = [100000000] * 49
        for n in (1, 9, 17, 25):
            gaps[n : n + 2] = [150000000, 250000000]
        r = peaks(gaps, 150)
        self.assertEqual(r["indices"], [3, 11, 19, 27])
        self.assertTrue(r["pass_time"])

    def test_archive(self):
        data = json.loads((PUBLIC / "guest.json").read_text())
        self.assertEqual(report(data), json.loads((PUBLIC / "score.json").read_text()))
        self.assertEqual(sum(r["cancellations"] for r in data.values()), 10)
        row = data["native1"]["rows"][0]
        row["md"]["decisions"][0][2] += 1
        with self.assertRaises(ValueError):
            score(row)
