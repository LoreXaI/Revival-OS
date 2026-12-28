# SPDX-License-Identifier: GPL-3.0-or-later
"""Regression checks independent of comparative scores."""

import unittest
from math import ceil

from .workloads import (
    MD_MIB,
    SMB_MIB,
    Load,
    ack_delay,
    interaction,
    releases,
    run,
    verdict,
)


class TestServices(unittest.TestCase):
    def test_equal_offer_and_control(self):
        for steady in (False, True):
            native, wakes = releases("native", steady)
            even, _ = releases("even", steady)
            self.assertEqual(len(native), MD_MIB * 16)
            self.assertEqual(len(even), len(native))
            self.assertEqual((native[0], native[-1]), (even[0], even[-1]))
            self.assertGreater(sum(wakes.values()), 0)
        no_md = run("off")[1]
        for arm in ("native", "budget"):
            self.assertEqual(run(arm, Load(detached=True))[1], no_md)

    def test_payload_and_cost(self):
        for kib in (256, 1024, 2048, 8192):
            ref, _ = run("off", Load(read_kib=kib))
            row, gaps = run(
                "off",
                Load(
                    read_kib=kib,
                    per_mib=1000,
                    per_read=2000,
                    per_batch=10,
                    per_state=100,
                ),
            )
            count = ceil(SMB_MIB * 1024 / kib)
            self.assertEqual(len(gaps), count)
            self.assertEqual(sum(gaps), row["joint_us"])
            self.assertEqual(
                row["cpu_us"] - ref["cpu_us"],
                SMB_MIB * (1000 + 160) + count * (2000 + 200),
            )

    def test_drain_and_wakeup(self):
        ref, _ = run("native")
        row, _ = run("native", Load(per_wake=100))
        self.assertEqual(ref["md_cpu_us"], MD_MIB * 16 * round(9000 / 16))
        self.assertEqual(
            row["cpu_us"] - ref["cpu_us"], 100 * sum(releases("native")[1].values())
        )
        self.assertEqual(row["joint_us"], max(row["md_us"], row["smb_us"]))
        self.assertEqual(row["cpu_us"], row["md_cpu_us"] + row["smb_cpu_us"])

    def test_ack_interaction(self):
        a, b = run("off")
        c, d = run("off", Load(ack_hold=True))
        self.assertEqual(a["cpu_us"], c["cpu_us"])
        self.assertEqual(c["smb_us"] - a["smb_us"], (SMB_MIB // 7) * ack_delay())
        self.assertEqual(interaction(b, d, b, d)["ordinal_us"], [0, 0])

    def test_criteria_exclude_one_sided_wins(self):
        ref = {
            k: 100
            for k in ("md_us", "smb_us", "cpu_us", "max_us", "md4_kib", "joint_us")
        }
        self.assertEqual(verdict(ref, ref), (False,) * 4)
        self.assertEqual(
            verdict(ref, {**ref, "max_us": 90, "md4_kib": 95, "joint_us": 102}),
            (True, False, False, False),
        )
        self.assertFalse(verdict(ref, {**ref, "max_us": 85, "md4_kib": 94})[0])
        self.assertEqual(
            verdict(ref, {**ref, "md_us": 90, "joint_us": 98, "cpu_us": 98}),
            (False, True, True, True),
        )
        self.assertFalse(verdict(ref, {**ref, "md_us": 90, "smb_us": 103})[1])

    def test_ack_geometry_and_incomplete_check_rejected(self):
        with self.assertRaises(ValueError):
            run("native", Load(ack_hold=True, read_kib=512))
        with self.assertRaises(ValueError):
            verdict({"md_us": 0}, {})
