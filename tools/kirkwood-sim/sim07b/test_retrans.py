# SPDX-License-Identifier: GPL-3.0-or-later
import json
import unittest

from .retrans import PUBLIC, cluster, report, serialize


class RetransTest(unittest.TestCase):
    def setUp(self):
        self.w = json.loads((PUBLIC / "witness.json").read_bytes())

    def test_public_replay(self):
        d = report(self.w)
        self.assertEqual(serialize(d), (PUBLIC / "report.json").read_bytes())
        self.assertEqual(d["deficit85"], {"rx": 0, "tx": 271})
        self.assertEqual(d["b2"], [(526, 526, 0)])
        self.assertEqual(d["read47"]["before_fill"], 153)
        self.assertEqual(d["read47"]["remaining_ns"], 387464)
        self.assertEqual(
            d["split_low_high_by_absent_present"]["500"], [[60, 0], [2, 10]]
        )
        self.assertTrue(all(r["deficit"] == r["retx"] for r in d["ram"]))

    def test_late_original_is_not_assumed_to_be_a_copy(self):
        trace = self.w["igb"]
        for row in trace["tail"][153:162]:
            row[2] = 0
        self.assertLess(cluster(trace)["holes"][0]["newer_than_all"], 0)

    def test_missing_interval(self):
        trace = self.w["igb"]
        trace["tail"].pop(153)
        with self.assertRaises(ValueError):
            cluster(trace)

    def test_geometry_and_pilot(self):
        d = report(self.w)
        self.assertEqual(d["geometry"]["final_360"], 49)
        self.assertEqual(d["geometry"]["only_final_360"], 48)
        self.assertEqual(d["geometry"]["census"]["smb-122880"]["compatible"], 18)
        self.assertEqual(d["window"]["first_hits"], 108)
        self.assertEqual(d["window"]["continuous_hits"], 12)
        self.assertEqual(d["window"]["one_cut_hits"], 34)
        self.assertEqual(d["pilot"]["H"]["certain"], 471)
        self.assertEqual(d["pilot"]["H"]["possible"], 472)

    def test_controlled_comparisons(self):
        d = report(self.w)
        self.assertEqual(
            [x["driver_mac_residual_B"] for x in d["mac85"]], [36, 18, 0, 18, 18, 18]
        )
        self.assertEqual(d["window"]["changed_last"], 15)
        self.assertEqual(d["matched"]["2/high"], {"positive": 5, "windows": 5})
        self.assertEqual(d["frames"]["eth06-f6-92-d-b2"]["predicted"], 35545)
        for group in self.w["ram"]["groups"].values():
            for x in group:
                self.assertFalse(any(x["nic_deltas"].values()))
                for counters in x["host_deltas"].values():
                    self.assertFalse(any(counters.values()))
