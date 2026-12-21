"""Cross-check rank inversion against exhaustive Fisher tests, with ties."""
from itertools import product
from random import Random
import unittest

from . import worker_design as w


class TestWorkerOrder(unittest.TestCase):
    def test_orders(self):
        for n, count in [(4, 6), (6, 20), (8, 70)]:
            group = w.orders(n)
            self.assertEqual(len(set(group)), count)
            self.assertTrue(all(sum(z) == 0 for z in group))
            with self.assertRaises(ValueError):
                w.exact((0,)*n, (1,)*n)

    def test_sharp_null(self):
        for n in (4, 6, 8):
            group = w.orders(n)
            for y in [list(range(n)), [1]*n, [0, 0, 1, 1]*2 if n == 8 else [0]*(n-1)+[1]]:
                count = 0
                for z in group:
                    num, den = w.exact(y, z)
                    count += num * 20 <= den
                self.assertLessEqual(count, len(group)//20)
                if len(set(y)) == 1:
                    self.assertEqual(count, 0)

    def test_inversion(self):
        rng = Random(23)
        for n in (4, 6, 8):
            for _ in range(40):
                y = [rng.randint(-9, 9) for i in range(n)]
                z = rng.choice(w.orders(n))
                bound = w.critical(y, z)
                for shift in (-24, 0, 24) if bound is None else (bound-1, bound, bound+1):
                    adjusted = [24*v - shift*a for v, a in zip(y, z, strict=True)]
                    num, den = w.exact(adjusted, z)
                    self.assertEqual(num * 20 <= den, bound is not None and shift < bound)

    def test_replay(self):
        rows = w.replay([-40, 20, 10, -10, 90, -30])
        self.assertEqual([row["significant"] for row in rows], [1,1,3,10,10,11,20,20,20,20])

    def test_tied_responses(self):
        for z in w.orders(6):
            for y in product((0, 1), repeat=6):
                num, den = w.exact(y, z)
                self.assertEqual(num*20 <= den, w.critical(y, z) > 0)

    def test_first_period_effect(self):
        z = w.orders(6)[0]
        # Extra cost in the second period only after direct can mimic a gain.
        y = [int(sign > 0) for sign in z]
        self.assertEqual(w.exact(y, z), (1, 20))
        self.assertFalse(all(sum(a*v for a, v in zip(z, y) if a == o) > 0 for o in (-1, 1)))
