# SPDX-License-Identifier: GPL-3.0-or-later
"""Run with python3 -B -m unittest mem04b.ack_test. No boot."""

import json
import unittest

from . import ack

PUBLIC = ack.HERE.parents[2] / "wiki/docs/testing/evidence/mem04b/v1/ack.json"


class TestFirstWrite(unittest.TestCase):
    def test_hypothesis_without_ack(self):
        for k, w in zip(
            ack.BUDGETS, (46336, 269328, 524176, 556032, 1048712), strict=True
        ):
            for n in range(2, 6):
                b = k * 1024 or 44800
                self.assertEqual(ack.forecast(b, n)["copied"], w)
                self.assertEqual(ack.dynamic(b, [], n), w)

    def test_memory_precedes_backlog(self):
        release = [("D", (14480, 43440, 93056))]
        for k, w in [(512, 524176), (544, 584992)]:
            self.assertEqual(ack.dynamic(k * 1024, release), w)
        self.assertEqual(ack.dynamic(544 * 1024, [("D", None)]), 556032)
        self.assertEqual(ack.dynamic(44800, [("J", (14480, 43440, 88896))]), 86880)

    def test_header_sensitivity(self):
        release = [("J", (14480, 43440, 87584))]
        self.assertEqual(ack.dynamic(262144, release, after=3), 304080)
        self.assertEqual(ack.dynamic(262144, release, after=20), 260640)

    def test_archive(self):
        ack.check_plan()
        data = json.loads(PUBLIC.read_bytes())
        result = ack.report(data)
        self.assertEqual(result["forecast_exact"], 23)
        self.assertEqual(result["stress_unique_exact"], 29)
        self.assertEqual(result["conditional_unique_exact"], 30)
        self.assertEqual(
            result["events"], {"ack_pairs": 234, "space_checks": 215, "expand_pass": 4}
        )
        self.assertEqual(
            result["first_advance"],
            {"during": 11, "release": 7, "outside": 1, "none": 11},
        )
        json.dumps(result, allow_nan=False)
        data["cases"][0]["events"][3][6] = 0
        with self.assertRaises(ValueError):
            ack.report(data)

    def test_coverage(self):
        for lines in (["ABH 0 513"], ["ABH 1 1"], ["ABH 0 1", "ABE S 0"]):
            with self.assertRaises(ValueError):
                ack.parse(lines)
