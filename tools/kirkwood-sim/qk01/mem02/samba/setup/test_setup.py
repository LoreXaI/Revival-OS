# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic schema tests only. No sockets or subprocesses."""
import unittest
from copy import deepcopy

from mem02.samba.net import check as net
from mem02.samba.setup.check import validate


def sample():
    # A full READ has two first operations and 2 x 68 repeat operations.
    stages = {
        key: dict(n=n, cpu_ns=cpu, wall_ns=cpu + 1)
        for key, n, cpu in [
            ("start", 1, 45), ("socket", 2, 10), ("bind", 2, 10), ("alg_set_key", 2, 10),
            ("finish", 1, 30), ("close_parent", 2, 20),
            ("accept4_first", 2, 20), ("accept4_repeat", 136, 1360),
            ("close_child_first", 2, 30), ("close_child_repeat", 136, 1500),
            ("empty", 256, 256),
        ]
    }
    # Including nested times again would exceed TX. Empty loop is outside TX.
    return dict({name: 0 for name in net.MEASURES},
                schema="mem02-s1-setup-v1", variant="stock", stage="full", verified=True,
                driver_cbc="cbc-aes-aesni", driver_ecb="ecb-aes-aesni", payload_B=8388608,
                payload_mod64=8, workspace_B=122912, usable_B=122912, gather_B=8388688,
                inplace_B=8388688, cbc=69, ecb=69, cbc_B=8388752, ecb_B=8388704,
                setup=6, accept=138, send=138, recv=138, close=140,
                cpu_ns=3000, wall_ns=3010, end_ns=3011, start_ns=1,
                held_ns=3000, verify_wall_ns=1, stages=stages,
                empty_loop_wall_ns=1024, empty_loop_cpu_ns=512)


class TestSetup(unittest.TestCase):
    row = dict(argv=["stock", "full", "8"])

    def test_isolation(self):
        j = sample()
        self.assertTrue(validate(self.row, j, host=True))
        with self.assertRaises(ValueError):
            validate(self.row, j)
        with self.assertRaises(ValueError):
            net.check(self.row, j, "cbc-aes-aesni", "ecb-aes-aesni")

    def test_counts_and_coverage(self):
        for slot, bucket in sample()["stages"].items():
            for field, value in [("n", bucket["n"] + 1), ("n", True), ("wall_ns", -1),
                                 ("cpu_ns", None), ("cpu_ns", 1 << 64), ("extra", 1)]:
                j = sample()
                j["stages"][slot][field] = value
                with self.subTest(slot=slot, field=field), self.assertRaises(ValueError):
                    validate(self.row, j, host=True)
        for changes in [dict(schema="mem02-s1-net-v1"), dict(empty_loop_cpu_ns=255),
                        dict(empty_loop_wall_ns=256), dict(accept=2), dict(majflt=1),
                        dict(stages={}), dict(verified=False)]:
            with self.assertRaises(ValueError):
                validate(self.row, dict(sample(), **changes), host=True)

    def test_nested_or_total_exceeded(self):
        j = sample()
        for clock in ("cpu_ns", "wall_ns"):
            for name in ("socket", "bind", "alg_set_key", "close_parent",
                         "start", "finish", "accept4_repeat", "close_child_repeat"):
                bad = deepcopy(j)
                bad["stages"][name][clock] += 100
                with self.subTest(clock=clock, name=name), self.assertRaises(ValueError):
                    validate(self.row, bad, host=True)

    def test_keep_below_resolution_reading(self):
        j = sample()
        j["stages"]["alg_set_key"]["cpu_ns"] = 0
        self.assertTrue(validate(self.row, j, host=True))
