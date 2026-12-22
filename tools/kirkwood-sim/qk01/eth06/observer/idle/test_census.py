# SPDX-License-Identifier: GPL-3.0-or-later
import json
from pathlib import Path
import unittest
from . import census


class Census(unittest.TestCase):
    def setUp(self):
        self.base = dict(system_ticks=[48,0,156,896,0,0,0,0], busy_ticks=204, task_creations=366)

    def test_equal_density(self):
        for k in (0, 1, 3):
            run = census.simulate(self.base, [33]*10+[36], k)
            self.assertAlmostEqual(run["mean_pct"], 204/11, places=5)

    def test_one_cpu(self):
        # A burst overflows the first second, then drains on the same core.
        run = census.simulate(self.base, [400]+[0]*10, 3)
        self.assertAlmostEqual(run["mean_pct"], (2040 + 3*34)/110, places=5)
        with self.assertRaises(ValueError):
            census.simulate(self.base, [0]*10+[400], 3)

    def test_archived(self):
        root = Path(__file__).resolve().parents[6]/"wiki/docs/testing/evidence/eth06/idle-census-v1"
        data = census.pinned(root/"inputs.json", "35068d114bc5b1e353ecd18d5c5505cc12a201202dbd75a70ce3fcc128dfc734")
        self.assertEqual(census.report(data), json.loads((root/"simulation.json").read_bytes()))
        data["traces"]["near"]["bins"][0] += 1
        with self.assertRaises(ValueError):
            census.report(data)
