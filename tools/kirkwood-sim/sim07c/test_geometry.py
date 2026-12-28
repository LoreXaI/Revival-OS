# SPDX-License-Identifier: GPL-3.0-or-later
import unittest
from hashlib import sha256
from pathlib import Path

from . import geometry as g


class GeometryTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = g.corpus()
        cls.result = g.report()

    def test_plan_and_controls(self):
        plan = (
            Path(g.__file__)
            .with_name("GEOMETRY.md")
            .read_bytes()
            .split(b"\n## Risultati")[0]
        )
        self.assertEqual(sha256(plan).hexdigest(), g.PLAN)
        for group in self.result["prefix_KiB"].values():
            dev = group["development"]["scores"]
            val = group["transfer"]["scores"]
            self.assertEqual(dev["first"]["hits"] + val["first"]["hits"], 34)
            self.assertEqual(dev["frame"]["hits"] + val["frame"]["hits"], 12)
        primary = self.result["prefix_KiB"]["96"]
        self.assertEqual(primary["chosen"], "recent")
        self.assertEqual(primary["transfer"]["scores"]["recent"]["hits"], 32)
        self.assertFalse(primary["passes"])

    def test_no_future_access(self):
        def stop_after(series, limit):
            sent = 0
            for n, t in series:
                yield n, t
                sent += n
                if sent >= limit:
                    self.fail("read beyond decision")

        for w, rows in self.data.values():
            for total, events in rows:
                for limit in (65536, 98304, 114688):
                    self.assertEqual(
                        g.prefix(events, w, total, limit),
                        g.prefix(stop_after(events, limit), w, total, limit),
                    )

    def test_no_training_from_w04(self):
        rows = g.examples(self.data, 98304)
        with self.assertRaises(ValueError):
            g.train(rows)
        hold = rows["W04a"]
        hold[:] = [(x, 1, t) for x, _, t in hold]
        out = g.compare(rows)
        self.assertEqual(out["chosen"], self.result["prefix_KiB"]["96"]["chosen"])
        self.assertNotEqual(
            out["transfer"], self.result["prefix_KiB"]["96"]["transfer"]
        )

    def test_forks(self):
        pairs = self.result["pairs"]
        self.assertEqual(len(pairs["discordant"]), 15)
        self.assertEqual(pairs["summary"]["different_rx_first"], 8)
        self.assertEqual(pairs["summary"]["equal_rx_first"], 6)
        for key, n in zip(("64", "96", "112"), (15, 4, 1), strict=True):
            self.assertEqual(pairs["future_forks"][key]["unseen_tx_forks"], n)
            self.assertEqual(pairs["future_forks"][key]["predicted_distinct"], 0)
