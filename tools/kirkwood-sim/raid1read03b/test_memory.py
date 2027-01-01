# SPDX-License-Identifier: GPL-3.0-or-later
import unittest

from raid1read03.cache import budget
from .memory import footprint, geometry


class MemoryTests(unittest.TestCase):
    def test_capacity_breaks(self):
        self.assertEqual(footprint(264, 0, 512, 248)["turnover_min_mib"], 0)
        self.assertEqual(footprint(264, 0, 512, 249)["turnover_min_mib"], 1)
        self.assertEqual(footprint(264, 264, 512, 0)["turnover_min_mib"], 16)
        with self.assertRaises(ValueError):
            footprint(264, 0, 512, 512)

    def test_prior_model(self):
        for r in geometry():
            if r["dose_mib"] != 264:
                continue
            crossed = budget(r["ram_mib"]*256, r["unavailable_mib"])[
                "keep" if r["client"] == "loopback" else r["client"]]
            self.assertEqual(crossed is not None, r["turnover_min_mib"] > 0)

    def test_server_at_fixed_budget(self):
        for d in (117, 264, 512):
            rows = {r["client"]: r for r in geometry()
                    if (r["ram_mib"], r["unavailable_mib"], r["dose_mib"]) == (512, 64, d)}
            self.assertEqual(rows["separate"]["cold_mib"], d)
            self.assertEqual(rows["loopback"]["cold_mib"], 2*d)
            self.assertEqual(rows["release8"]["cold_mib"], d+8)
