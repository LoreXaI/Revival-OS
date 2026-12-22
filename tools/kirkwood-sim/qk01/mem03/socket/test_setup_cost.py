# SPDX-License-Identifier: GPL-3.0-or-later
import unittest

from .test_utility import synthetic
from .setup_cost import compare


class Costs(unittest.TestCase):
    def test_scopes(self):
        rows = synthetic()
        for row in rows[:2]:
            row["result"]["stages"]["accept4_first"]["cpu_ns"] = 100
        x = compare(rows)
        self.assertIsNone(x["worker_saving_ns"])
        self.assertEqual(x["saved_pairs_in_message_replay"], 832)
        for key, scale in (("cpu_ns", 1), ("wall_ns", 2)):
            s = x["observed_stock"][key]
            self.assertEqual(s["parent_leaf_total"], 56 * scale)
            self.assertEqual(s["parent_lifecycle_inclusive"], 91 * scale)
            self.assertEqual(s["serial_parent_leaves_after_first"], 48 * scale)
            self.assertEqual(s["first_pairs_total"], 28 * scale)
            self.assertEqual(s["repeated_pairs_total"], 1664 * scale)
            self.assertEqual(s["empty_inner_mean"], scale)
            self.assertEqual(s["empty_loop_per_iteration"], 2 * scale)

    def test_reject_incomplete(self):
        with self.assertRaises(ValueError):
            compare(synthetic()[:-1])

    def test_strict_balanced_test(self):
        from itertools import product
        from .setup_cost import rejection_curve
        curve = rejection_curve()
        x = curve["rejection_fraction"]
        for values in x.values():
            self.assertEqual(values, sorted(values))
        # Equal pairs of order groups must still count ties as failures.
        values = [s * d for d in (40, 20, 10, 10, 90, 30) for s in (1, -1)]
        minima = [min(v) for v in product(values, repeat=3)]
        expected = sum(a+b > -20 for a in minima for b in minima) / 12**6
        self.assertEqual(x["common"][curve["effects_ms_per_get"].index(10)], expected)
