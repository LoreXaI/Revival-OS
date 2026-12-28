# SPDX-License-Identifier: GPL-3.0-or-later
"""RAID1 check admission and foreground interference."""

from unittest import TestCase

from .barrier import ALIAS, REGION, SlotGate, bucket, report, simulate


class BarrierTests(TestCase):
    def test_hash_arm32(self):
        self.assertEqual(bucket(0), 0)
        self.assertEqual(bucket(REGION - 1), 0)
        self.assertEqual(bucket(REGION), 391)
        self.assertEqual(
            next(i for i in range(1, 1024) if not bucket(i * REGION)), ALIAS
        )
        self.assertEqual(ALIAS, 987)

    def test_grants_do_not_accumulate(self):
        gate = SlotGate(1, 32)
        self.assertEqual([gate.reserve(0) for _ in range(5)], [0, 0, 3907, 3907, 7813])
        self.assertEqual(
            [gate.reserve(1000000) for _ in range(3)], [1000000, 1000000, 1003907]
        )

    def test_fairness(self):
        for mode in ("pre", "post", "last", "free"):
            for depth in (4, 32):
                trial = simulate(mode=mode, depth=depth, phase=1000)
                for arrival, start, end in trial["writes"]:
                    # While this writer sleeps, a previously raised barrier
                    # may dispatch. A newly raised one would violate nr_waiting.
                    self.assertFalse(
                        any(arrival <= r < start for r, _, _, _ in trial["records"])
                    )
                    # A concurrent raise may reserve, but sync I/O never
                    # overlaps a pending write to the same bucket.
                    self.assertFalse(
                        any(
                            issue < end and start < done
                            for _, issue, _, done in trial["records"]
                        )
                    )
                for r, issue, last, done in trial["records"]:
                    self.assertTrue(r <= issue <= last < done)
                self.assertEqual(
                    trial["summary"]["peak_active"],
                    min(depth, 31) if mode != "pre" else 2,
                )
                self.assertEqual(
                    trial["summary"]["peak_raised"], depth if mode != "pre" else 2
                )

    def test_service_exact(self):
        for mode in ("free", "pre", "post", "last"):
            row = simulate(mode=mode, writes=0, phase=0)["summary"]
            self.assertEqual(row["check_KiB"], 32768)
            self.assertEqual(row["member_service_us"], [512 * 652] * 2)
            self.assertEqual(row["compare_us"], 512 * 20)
            self.assertEqual(
                row["check_us"],
                512 * 652 + 20 if mode == "free" else 996094 + 2 * 652 + 20,
            )
            self.assertIsNone(row["p95_write_us"])
            self.assertLessEqual(row["busy_us"], row["check_us"])

    def test_distant_bucket_and_alias(self):
        for mode in ("free", "pre", "post", "last"):
            ref = simulate(mode=mode, phase=1000)
            self.assertEqual(ref, simulate(mode=mode, phase=1000, region=ALIAS))
            other = simulate(mode=mode, phase=1000, region=1)
            self.assertEqual(other["summary"]["max_write_wait_us"], 0)
            self.assertGreater(other["summary"]["max_write_us"], 41)
            self.assertEqual(
                ref["writes"],
                simulate(mode=mode, phase=1000, members=(96, 96, 96))["writes"],
            )

    def test_frozen_and_negative_controls(self):
        data = report()
        self.assertGreaterEqual(data["successes"], data["required"])
        for case in ({"members": (96, 24)}, {"windows": 4}, {"depth": 1}):
            a, b = (
                simulate(mode=m, phase=1000, **case)["summary"] for m in ("pre", "post")
            )
            self.assertEqual(a["max_write_us"], b["max_write_us"])
            self.assertLess(a["mean_barrier_us"], b["mean_barrier_us"])

    def test_finite_pressure(self):
        for mode in ("pre", "post", "free"):
            trial = simulate(mode=mode, writes=1024, phase=1000, period=40)
            self.assertEqual(len(trial["writes"]), 1024)
            self.assertEqual(len(trial["records"]), 512)
            self.assertEqual(
                trial["summary"]["finish_us"],
                max(trial["records"][-1][3], trial["writes"][-1][2]),
            )
            self.assertEqual(
                trial["summary"]["member_service_us"], [512 * 652 + 1024 * 41] * 2
            )

    def test_unsupported(self):
        for opts in (
            {"members": (32,)},
            {"period": 0},
            {"depth": 33},
            {"phase": -1},
            {"region": 1024},
            {"writes": 4097},
            {"mode": "repair"},
        ):
            with self.assertRaises(ValueError):
                simulate(**opts)
