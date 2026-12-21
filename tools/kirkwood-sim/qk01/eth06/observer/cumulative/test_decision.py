"""Offline regression for worker CPU inference. No collector dependencies."""
from itertools import combinations
import json
from random import Random
import unittest

if __package__:
    from .decision import decide
else:
    from decision import decide


class DecisionTest(unittest.TestCase):
    def evaluate(self, deltas, dose=10, threshold=39400):
        return decide(["AB", "BA"] * (len(deltas)//2),
                      [200+x for x in deltas], [200]*len(deltas), dose, threshold)

    def test_constant_and_units(self):
        for n, denominator in ((6, 20), (8, 70)):
            for dose in (1, 5, 10, 20):
                result = self.evaluate([4*dose]*n, dose)
                self.assertEqual(json.loads(json.dumps(result, allow_nan=False)), result)
                self.assertEqual(result["effect"]["mean"]["ms_per_get"], 40)
                self.assertEqual(result["effect"]["median"]["ms_per_mib"], 40/49)
                self.assertEqual(result["lower95"]["ms_per_get"], 40)
                self.assertEqual(result["exact"], {
                    "numerator": 1, "denominator": denominator,
                    "ties_including_observed": 1, "reject_zero_5pct": True})
                self.assertTrue(result["utility"]["lower95_above"])
                self.assertTrue(result["both_orders"]["mean_positive"])

    def test_utility_equality_is_not_above(self):
        row = self.evaluate([40]*6, threshold=40000)
        self.assertTrue(row["exact"]["reject_zero_5pct"])
        self.assertFalse(row["utility"]["mean_above"])
        self.assertFalse(row["utility"]["lower95_above"])
        row = self.evaluate([40]*5 + [80], threshold=40000)
        self.assertTrue(row["utility"]["mean_above"])
        self.assertFalse(row["utility"]["lower95_above"])

    def test_ties_and_harm(self):
        for n, denominator in ((6, 20), (8, 70)):
            row = self.evaluate([0]*n)
            self.assertEqual(row["exact"]["numerator"], denominator)
            self.assertEqual(row["exact"]["ties_including_observed"], denominator)
            self.assertEqual(row["effect"]["zero"], n)
            self.assertFalse(row["both_orders"]["median_positive"])
            self.assertFalse(row["exact"]["reject_zero_5pct"])
            self.assertEqual(row["lower95"]["ms_per_get"], 0)
            row = self.evaluate([-2]*n)
            self.assertEqual(row["exact"]["numerator"], denominator)
            self.assertEqual(row["effect"]["negative"], n)
            self.assertEqual(row["lower95"]["ms_per_get"], -2)

    def test_inclusive_boundaries(self):
        # One alternative ties the observed maximum at n=6.
        row = self.evaluate([0, 0, 1, 1, 1, 1])
        self.assertEqual(row["exact"]["numerator"], 2)
        self.assertFalse(row["exact"]["reject_zero_5pct"])
        # Two tied alternatives at n=8 pass, three tied alternatives fail.
        for zeros, accepted in ((2, True), (3, False)):
            row = self.evaluate([0, 1]*zeros + [1, 1]*(3-zeros) + [1, 0])
            self.assertEqual(row["exact"]["numerator"], zeros+1)
            self.assertEqual(row["exact"]["reject_zero_5pct"], accepted)
            self.assertEqual(row["lower95"]["ms_per_get"] > 0, accepted)

    def test_order_direction(self):
        row = self.evaluate([4, -1, 4, -1, 4, -1])
        self.assertEqual(row["by_order"]["BA"]["mean"]["ms_per_get"], -1)
        self.assertEqual(row["by_order"]["AB"]["median"]["ms_per_get"], 4)
        self.assertTrue(row["exact"]["reject_zero_5pct"])
        self.assertFalse(row["both_orders"]["mean_positive"])
        self.assertFalse(row["both_orders"]["median_positive"])

    def test_chronological_stock(self):
        # First minus second, worker-aa-v1. The saving is purely hypothetical.
        d = [4, -2, -1, 1, -9, 3]
        counts = []
        for gain in (0, 1, 2, 4, 5, 6, 7, 8, 10, 11):
            passes = 0
            for subset in combinations(range(6), 3):
                order = ["AB" if i in subset else "BA" for i in range(6)]
                stock = [200+gain+(v if i in subset else -v) for i,v in enumerate(d)]
                row = decide(order, stock, [200]*6, 1, 39400)
                passes += row["exact"]["reject_zero_5pct"]
            counts.append(passes)
        self.assertEqual(counts, [1, 1, 3, 10, 10, 11, 20, 20, 20, 20])

    def test_reject_ambiguous(self):
        args = [["AB", "BA"]*3, [150]*6, [100]*6, 10, 39400]
        for i, bad in enumerate([
            [("AB", "BA")*3, ["AB"]*6, ["AB", "BA"]*2, ["AB", "BA"]*5,
             ["AB", "ba"]*3, ["AB", None]*3, ["AB", "BA "]*3],
            [[2]*5, (2,)*6, "150000", None], [[2]*7, [None]*6],
            [2, 0, 10.0, True, None, "1"],
            [-1, 0, 1.0, "39400", True, None, 2**53]]):
            for value in bad:
                with self.subTest(field=i, bad=value), self.assertRaises(ValueError):
                    decide(*args[:i], value, *args[i+1:])
        for i in (1, 2):
            for value in (0, -1, None, "3", 29.0, float("nan"), True, 2**53):
                with self.subTest(field=i, bad=value), self.assertRaises(ValueError):
                    decide(*args[:i], [2]*5+[value], *args[i+1:])

    def test_inversion_independent(self):
        # Score the chronological outcomes under each reassignment. Units
        # are 1/24 of a tick, so all crossings are represented exactly.
        rng = Random(107)
        for n in (6, 8):
            signs = [[1 if i in s else -1 for i in range(n)]
                     for s in combinations(range(n), n//2)]
            for z in signs:
                d = [rng.randrange(-9, 10) for _ in z]
                order = ["AB" if i == 1 else "BA" for i in z]
                row = decide(order, [200+x*y for x,y in zip(z,d)], [200]*n, 10, 39400)
                boundary = round(24 * row["lower95"]["ms_per_get"])
                for h in (0, boundary-1, boundary, boundary+1):
                    adjusted = [24*x-h*y for x,y in zip(d,z)]
                    def score(v):
                        return sum(a*b for a,b in zip(v, adjusted))
                    observed = score(z)
                    count = sum(score(v) >= observed for v in signs)
                    self.assertEqual(count * 20 <= len(signs), h < boundary)
                    if h == 0:
                        self.assertEqual(count, row["exact"]["numerator"])


if __name__ == "__main__":
    unittest.main()
