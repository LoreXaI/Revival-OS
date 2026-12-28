# SPDX-License-Identifier: GPL-3.0-or-later
"""SIM-08. Arithmetic, accounting and predeclared check scenarios."""

import unittest

from .governor import harmonics, peak, simulate, speed, wheel_deadline


class GovernorTests(unittest.TestCase):
    def test_speed_unsigned_long_and_quantum(self):
        self.assertEqual(speed((1 << 32) + 513, 0, 0, 100), 257)
        for t, expected in [(99, 32769), (100, 16385), (199, 16385), (200, 10923)]:
            self.assertEqual(speed(65792, 256, t, 100), expected)
        self.assertEqual(speed(65792, 256, 99, 100, fine=True), 32769)
        self.assertEqual(speed(65792, 256, 100, 100, fine=True), 32444)
        with self.assertRaises(ValueError):
            speed(1, 2, 0, 100)

    def test_window_and_last(self):
        row = simulate(array_sectors=512, depth=1, cap=None)["summary"]
        self.assertEqual(row["completed_KiB"], 256)
        self.assertEqual(row["member_KiB"], 512)
        self.assertEqual(row["checks"], 1)
        self.assertEqual(row["checkpoints"], 3)
        self.assertEqual(peak([[0], [99999], [100000]], 100000, 0), 128)

    def test_rolling_marks(self):
        normal = simulate(capacity=64, size=512, cap=8)
        marks = normal["rotations"]
        self.assertEqual([r[2:] for r in marks[:10]], [[0, 0]] * 10)
        self.assertEqual(marks[10][2:], marks[0][:2])
        slow = simulate(capacity=64, size=512, cap=8, mark_s=9)
        for k in ("events", "suspensions"):
            first = marks[10][0] * 10000
            self.assertEqual(
                [r for r in normal[k] if r[0] < first],
                [r for r in slow[k] if r[0] < first],
            )

    def test_first_stop_and_checkpoints(self):
        # 31 outstanding 64 KiB requests, stopping on an even submission.
        study = simulate(capacity=96, size=1536)
        start, stop, done, issued = study["suspensions"][0]
        self.assertEqual(done, 32768 + 64)
        self.assertEqual(issued - done, 31 * 64)
        self.assertEqual(stop - start, 500000)
        # 1/16 of max_sectors. One fewer 64 KiB block moves the drain across a check.
        for sectors, completion in [(1048448, 32768), (1048576, 32832)]:
            study = simulate(capacity=96, array_sectors=sectors, wheel=True)
            a, b, c, d = study["suspensions"][0]
            self.assertEqual((c, d), (completion, 32896))
            self.assertEqual(b, (a // 10000 + 51) * 10000)
            self.assertEqual(study["summary"]["completed_KiB"], sectors // 2)

    def test_wheel(self):
        for tick in range(8):
            self.assertEqual(wheel_deadline(tick, 10), tick + 11)
            self.assertEqual(wheel_deadline(tick, 25), tick + 26)
            deadline = wheel_deadline(tick, 75)
            self.assertEqual(deadline % 8, 0)
            self.assertIn(deadline - tick, range(76, 84))

    def test_drains_and_opportunity_cost(self):
        p = {
            "cap": None,
            "capacity": 64,
            "size": 16,
            "depth": 16,
            "latency_us": 1000,
            "cpu_us_per_mib": 16000,
        }
        idle = simulate(**p)["summary"]
        self.assertEqual(idle["io_drains"], 0)
        self.assertEqual(idle["cpu_us"], 256000)
        rows = [simulate(**p, busy=True, io_depth=d)["summary"] for d in (1, 4, 16)]
        self.assertGreater(rows[0]["io_drains"], rows[1]["io_drains"])
        self.assertGreater(rows[1]["io_drains"], rows[2]["io_drains"])
        self.assertGreater(rows[0]["duration_us"], idle["duration_us"])
        self.assertEqual([v["cpu_us"] for v in rows], [idle["cpu_us"]] * 3)

    def test_no_cap_backpressure(self):
        s = simulate(capacity=10, cap=32, size=128)["summary"]
        self.assertEqual(s["sleeps"], 0)
        self.assertEqual(s["speed_MiB_s"], 10)
        self.assertEqual(
            simulate(cap=1, size=32, min_kib_s=100000)["summary"]["sleeps"], 0
        )

    def test_frozen_predictions(self):
        p = {"capacity": 96, "size": 1536}
        cold = simulate(**p)["summary"]
        short = simulate(**p, sleep_ms=100)["summary"]
        alternative = simulate(**p, variant="budget")["summary"]
        self.assertGreater(short["completed_peak_100ms_KiB"], 6144)
        self.assertLessEqual(
            alternative["completed_peak_100ms_KiB"],
            0.70 * cold["completed_peak_100ms_KiB"],
        )
        self.assertLessEqual(
            abs(alternative["speed_MiB_s"] / cold["speed_MiB_s"] - 1), 0.05
        )
        self.assertGreater(alternative["sleeps"], cold["sleeps"])

    def test_budget_and_dynamic_change(self):
        rows = simulate(
            capacity=96,
            size=128,
            variant="budget",
            changes=[(1000000, 8), (2000000, 32)],
        )["events"]
        second = sum(r[2] for r in rows if 1000000 <= r[0] < 2000000)
        self.assertLessEqual(second, 8192)
        self.assertGreaterEqual(second, 8192 - 256)
        self.assertEqual(sum(r[2] for r in rows), 131072)
        rows = simulate(capacity=96, size=128, variant="budget", wake_us=250000)[
            "events"
        ]
        # A late wake cannot bank 250 ms of allowance. At most 3 whole windows.
        self.assertLessEqual(peak(rows, 1000, 0), 384)

    def test_interruption_during_wait(self):
        for variant in ["native", "fine", "proportional", "budget"]:
            result = simulate(size=128, capacity=96, variant=variant, cancel_us=500000)
            summary = result["summary"]
            self.assertTrue(summary["interrupted"])
            self.assertEqual(summary["completed_KiB"], 64 * len(result["events"]))
            self.assertLess(result["events"][-1][0], 500000)
            self.assertLessEqual(result["events"][-1][1], summary["duration_us"])
            self.assertGreaterEqual(summary["duration_us"], 500000)
            self.assertLess(summary["duration_us"], 1010000)
        self.assertEqual(simulate(cancel_us=0)["events"], [])

    def test_fixed_phase_controls(self):
        periodic = [[0, 1000000 * i, 64] for i in range(12)]
        self.assertEqual(harmonics(periodic), [0, 1, 1])
        with self.assertRaises(ValueError):
            harmonics(periodic[:-1])
        values = []
        for capacity in (30, 48, 64, 96, 128):
            args = {"capacity": capacity, "wheel": True, "array_sectors": 1048448}
            values.append(harmonics(simulate(**args)["events"])[1])
            self.assertLess(
                harmonics(simulate(**args, variant="budget")["events"])[1], 0.05
            )
        self.assertLess(values[0], 0.05)
        self.assertGreater(max(values[1:]), 0.25)

    def test_unsupported(self):
        for bad in [
            {"action": a} for a in ("resync", "repair", "recovery", "reshape")
        ] + [
            {"hz": 0},
            {"cap": -1},
            {"capacity": None},
            {"mark_s": 0},
            {"array_sectors": 255},
            {"depth": False},
            {"changes": [(3, 8), (2, 10)]},
        ]:
            with self.assertRaises(ValueError):
                simulate(**bad)
