# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent counts, time budgets, final-timer and admission checks."""

from unittest import TestCase

from mem04c import DATA, read, sata


class TestHC0(TestCase):
    def test_equal_frequency_different_order(self):
        for shape, expected in (("even", [100, 53, 1, 53]), ("pair", [50, 13, 2, 3])):
            events = sata.arrivals(shape, 100, 165000)
            self.assertEqual(sata.notification(events, "A"), [100, 3, 1, 3])
            self.assertEqual(sata.notification(events, "B"), expected)

    def test_final_underfilled_group(self):
        self.assertEqual(sata.notification([(101, 0)], "E"), [1, 253, 1, 253])
        # Without coalescence a masked IRQ can still serve both ports at once.
        self.assertEqual(sata.notification([(5, 0), (25, 1)], "A", 40), [1, 35, 2, 15])

    def test_accounting(self):
        for kib, depth in sata.GEOMETRIES:
            rows = [sata.chain([0] * 64, kib, depth, p) for p in ("A", "B")]
            for factor, r in zip([2, 1], rows):
                self.assertEqual(r[0], factor * 4096 // kib)
                self.assertEqual(r[3], depth * kib)
                self.assertEqual(r[5], 24000 + (40 + 10 * factor) * 1024 / kib)
                self.assertGreaterEqual(r[4], r[5] * 4)
                self.assertGreaterEqual(r[9], r[1])
            self.assertEqual(rows[0][5] - rows[1][5], 10240 // kib)

    def test_break_even_for_two_members(self):
        for fixed in (0, 10, 19, 20, 21, 40):
            a, b = [sata.chain([0] * 64, 128, 2, p, fixed=fixed) for p in ("A", "B")]
            # First command waits 3 + entry + command. Second posts 10 us later.
            self.assertEqual(a[9], 3 + 2 * (fixed + 20) - 10)
            self.assertEqual(b[9], 10 + 3 + fixed + 40)
            self.assertEqual(a[9] - b[9], fixed - 20)

    def test_commands_not_avoided(self):
        a, b, e = [sata.chain([0] * 64, 256, 1, p, fixed=0) for p in ("A", "B", "E")]
        self.assertEqual(a[5], b[5])
        self.assertEqual(b[5], e[5])
        self.assertEqual(e[4] - b[4], 16 * (250 - 10))
        self.assertGreater(b[4], a[4])

    def test_heterogeneous_members(self):
        a, b = [sata.chain([0] * 256, 128, 2, p, slower=True) for p in ("A", "B")]
        self.assertEqual(a[0], b[0])
        self.assertGreater(b[1], a[1])

    def test_reject_incomplete_dose(self):
        with self.assertRaises(ValueError):
            sata.chain([0] * 3, 256, 1, "A")

    def test_residuals_at_both_boundaries(self):
        points = read(DATA / "counters.json")["samples"]
        profile = read(DATA / "profile.json")["measured"]
        for p, expected in enumerate(
            ([7, 0, 0, 9, 0, 9, 6, 0, 0], [0, 0, 0, 0, 0, 9, 0, 0, 0])
        ):
            stats = [point["members"][p] for point in points]
            self.assertTrue(all(stat[8] == 0 for stat in stats))
            # Absolute sector balances retain non-check I/O before the window.
            balance = [s[2] - 128 * (s[0] + s[1]) for s in stats]
            self.assertEqual(
                [max(balance) - x for x in balance], [128 * n for n in expected]
            )
            for i, block in enumerate(profile["intervals"]):
                self.assertEqual(
                    balance[i + 1] - balance[i], 128 * block["members"][p]["residual"]
                )
            self.assertEqual(
                profile["intervals"][4]["members"][p]["min_over128_if_whole"], 22
            )
        self.assertEqual(
            [r["read_minus_irq"] for r in profile["intervals"]],
            [3, 0, 0, 4, -6, 4, -1, 4],
        )

    def test_observed_denominators(self):
        self.assertEqual(sata.historic()["fewer"], 104)
        r = sata.reference()
        self.assertEqual(r["reads"] - r["irq_group"], 8)
        self.assertAlmostEqual(r["us_per_point_half"] * r["cpu_pp_half_10us"], 10, 3)
