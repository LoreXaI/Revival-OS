# SPDX-License-Identifier: GPL-3.0-or-later
"""Check public S5 summaries, conservation and the bound based on previously issued blocks."""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from . import resumes


class ReturnTests(unittest.TestCase):
    def test_pins(self):
        self.assertEqual(len(resumes.sources()), 18)
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            file = root / next(iter(resumes.sources().values()))[0]
            file.parent.mkdir(parents=True)
            file.write_bytes(b"corrupt")
            with self.assertRaises(ValueError):
                resumes.extract(root)

    def test_no_issue_and_progress(self):
        # 32 MiB/s, 32 MiB retired. Two blocks complete in the first
        # sleep, with denominator still 1. The second release drains the dose.
        row = {
            "profile": "native",
            "cap": 32,
            "ticks_total": [0] * 8,
            "md": {
                "sleeps_ns": [[340000000, 850000000], [850007000, 1360000000]],
                "duration_ns": 16000000000,
                "harmonics": [0, 0, 0],
            },
        }
        records = [
            [34, 85, 32769, 32897, 514, 512, 2, 2, 0, 1895, 5, 0, 0, -1, -1],
            [
                85,
                136,
                32897,
                16449,
                514,
                514,
                0,
                0,
                0,
                -1,
                7,
                7677,
                7677,
                143,
                14600000,
            ],
        ]
        counts = resumes.summarize(row, records)["counts"]
        self.assertEqual(counts["no_issue_with_progress"], 1)
        self.assertEqual(counts["no_issue_wall_us"], 7)
        self.assertEqual(counts["completed_before_no_issue"], 2)
        self.assertEqual(counts["clusters"], 1)
        self.assertEqual(counts["unchanged_operands"], 0)
        for column in (3, 4, 7, 8, 11, 12):
            with self.subTest(column=column):
                bad = records[0].copy()
                bad[column] += 1
                with self.assertRaises(ValueError):
                    resumes.summarize(row, [bad, records[1]])

    def test_public_replay(self):
        directory = resumes.PUBLIC.parent.parent / "v2"
        evidence = json.loads((directory / "resumes.json").read_text())
        result = resumes.report(evidence)
        self.assertEqual(result, json.loads((directory / "returns.json").read_text()))
        counts = result["groups"]["all"]["counts"]
        self.assertEqual(
            (counts["returns"], counts["no_issue"], counts["upper_misses"]),
            (1558, 431, 0),
        )
        self.assertEqual(result["groups"]["tight"]["counts"]["would_pass_before"], 259)
        del evidence["returns"]["native1-0"]
        with self.assertRaises(ValueError):
            resumes.report(evidence)
