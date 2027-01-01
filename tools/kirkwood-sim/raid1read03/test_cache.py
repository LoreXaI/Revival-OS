# SPDX-License-Identifier: GPL-3.0-or-later
import json
import unittest

from .cache import DEST, PIN, budget, reduce_arm


class CacheTests(unittest.TestCase):
    def test_guest(self):
        data = json.loads((DEST/"arms.json").read_bytes())
        self.assertEqual(data["cache_public_sha256"], PIN)
        rows = {k: reduce_arm(v) for k, v in data["arms"].items()}
        for run in ("cache1", "less1"):
            a, b = rows[run+"-keep"], rows[run+"-release8"]
            self.assertLess(a["first_pgscan_mib"][1], b["first_pgscan_mib"][0])
            self.assertLess(a["first_deficit_mib"][1], b["first_deficit_mib"][0])
            self.assertLess(a["grants_final"], b["grants_final"])
            self.assertAlmostEqual(a["inactive_growth_per_page_at64"] -
                                   b["inactive_growth_per_page_at64"], 1.)
        self.assertEqual(rows["cache1-release8"]["maxgap_between_markers_pages"], 128)
        self.assertEqual(rows["cache1-release8"]["final_marker_to_end_pages"], 9040)
        self.assertGreater(rows["less1-release8"]["first_deficit_mib"][0],
                           rows["less1-release8"]["first_pgscan_mib"][1])

    def test_imposed_budget(self):
        self.assertEqual(budget(136*256, 8), dict(keep=72, release8=128, separate=136))
        self.assertIsNone(budget(512*256, 0)["separate"])
