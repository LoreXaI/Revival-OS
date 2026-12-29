"""Small algebraic and synthetic fixtures, no campaign measurements."""
import unittest

import learn


def rows():
    return [dict(fold=f, case=c, order=o, mask=str(m),
                 app_ms=10, total_ms=20, ticks=30, p95=4, max=6)
            for f, c in (("train", "t1"), ("train", "t2"), ("select", "s1"))
            for o in ("AB", "BA") for m in learn.rules()]


class Policy(unittest.TestCase):
    def test_domain_and_actions(self):
        def oracle(x):
            r = bool(x & 6 or not x & 1)
            return {0: False, learn.R: r, learn.EMPTY: not x & 7,
                    learn.READ: r and bool(x & 8), 0x55555555: not x & 1,
                    0xfdfd: r and not x & 16, 0x5555: not x & 17,
                    0x01000100: x & 15 == 8}

        catalog = learn.rules()
        for x in range(32):
            self.assertEqual(set(catalog), set(oracle(x)))
            for mask, action in oracle(x).items():
                self.assertEqual((mask >> x) & 1, action)
                # Independent check on reduced C expressions in the fixed grammar.
                clauses = catalog[mask]["c"].split(" && ")
                def evaluate(clause):
                    if clause == "0u":
                        return False
                    a, op, b = clause.replace("(x & ", "").replace("u)", "").split()
                    return (x & int(a) == int(b[:-1])) == (op == "==")
                self.assertEqual(all(map(evaluate, clauses)), action)

    def test_ties_and_blindness(self):
        data = rows()
        result = learn.solve(data)
        self.assertEqual(result["winner_mask"], 0x55555555)
        self.assertEqual(result["manual_mask"], 0)
        self.assertEqual(result, learn.solve(reversed(data + [dict(fold="test")])))
        self.assertEqual(len(result["leave_one_case_out"]["train"]), 2)

    def test_front(self):
        data = rows()
        for r in data:
            if int(r["mask"]) == 0xfdfd:
                r["app_ms"] = 9
        outcome = learn.solve(data)
        self.assertEqual(outcome["auto"]["train_front"], [0xfdfd])
        self.assertAlmostEqual(outcome["auto"]["risk"][0xfdfd], -3)

    def test_invalid(self):
        data = rows()
        invalid = [data[:-1], data + data[:1]]
        for k, v in (("mask", "3"), ("fold", "other"), ("app_ms", float("nan")),
                     ("max", 3), ("ticks", 0), ("case", "s1")):
            invalid.append([dict(data[0], **{k:v})] + data[1:])
        for fixture in invalid:
            with self.assertRaises(ValueError):
                learn.solve(fixture)


if __name__ == "__main__":
    unittest.main()
