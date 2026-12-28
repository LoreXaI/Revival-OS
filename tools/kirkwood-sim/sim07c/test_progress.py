# SPDX-License-Identifier: GPL-3.0-or-later
import itertools
import json
import unittest
from hashlib import sha256
from pathlib import Path

from . import progress as p


class Progress(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = p.report()
        cls.runs = cls.data["runs"]
        cls.pairs = cls.data["one_minus_eight"]

    def test_equal_work(self):
        plan = (
            Path(p.__file__)
            .with_name("PROGRESS.md")
            .read_bytes()
            .split(b"\n## Risultati")[0]
        )
        self.assertEqual(sha256(plan).hexdigest(), p.PLAN)
        self.assertEqual(json.loads(json.dumps(self.data)), self.data)
        self.assertEqual((len(self.runs), len(self.pairs)), (27, 16))
        for r in self.runs:
            t = r["reached_ns"]
            self.assertEqual(len(t), 49)
            self.assertEqual(len(set(t)), len(r["native_gaps_ns"]))
            self.assertEqual(sum(r["common_8MiB"]["full_ns"]), t[47])
            self.assertEqual(r["common_8MiB"]["tail_ns"], t[48] - t[47])
        self.assertTrue(
            all(
                x["first_sink_delta_ns"] < 0
                and x["max_between_delta_ns"] < 0
                and x["worst_delta_ns"] < 0
                for x in self.pairs
            )
        )
        self.assertEqual(sum(x["get_delta_ns"] > 0 for x in self.pairs), 13)
        check = next(x for x in self.pairs if x["group"] == "b04-check")
        self.assertEqual((check["earlier_of_49"], check["earlier_of_6"]), (38, 0))

    def test_incomplete_or_incomparable(self):
        rows = [
            [500_000_000 * i, 500_000_000 * i + 1, 500_000_000 * (i + 1)]
            for i in range(7)
        ]

        def run(rows):
            return p.timeline("synthetic", "test", 8, 1, 4_000_000_000, rows)

        t = run(rows)
        self.assertEqual(t["reached_ns"][:8], [500_000_000] * 8)
        self.assertEqual(t["pauses_ge500"], list(range(1, 8)))
        self.assertRaises(ValueError, run, rows[:-1])
        self.assertRaises(ValueError, run, rows[::-1])
        self.assertRaises(ValueError, p.compare, dict(t, group="other", cap_MiB=1), t)

    def test_visibility(self):
        on = self.runs[-1]["first"]
        stamps = [
            on[k]
            for k in (
                "submit_ns",
                "matched_pre_gro_ns",
                "proxy_header_ns",
                "proxy_drain_ns",
                "callback_ns",
                "sink_ns",
            )
        ]
        self.assertTrue(all(a < b for a, b in itertools.pairwise(stamps)))
        for r in self.runs[:-1]:
            f = r["first"]
            self.assertIsNone(f["matched_pre_gro_ns"])
            self.assertEqual(f["proxy_header_ns"] is not None, r["group"] == "92-p4")
            if r["group"].startswith("93-") and r["depth"] == 1:
                self.assertEqual(
                    f["tcp_seen_in_gap_B"], r["cap_MiB"] * p.MIB + 136 + 129
                )

    def test_clock_mismatch(self):
        r = p.read("eth06/live-92-v1/physical.json")["admitted"][0]
        r["proxy"]["submit_to_header_ns"][0] += 1
        self.assertRaises(ValueError, p.physical, "test", r)
