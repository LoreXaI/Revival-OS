"""Light checks with synthetic labels and split/config enumeration."""
import unittest

from model import choose, fit, fixed_policy, grow, majority, target, vote
from pilot import FEATURES, PLAN, SPLITS, STAGES, demand, digest, grid
from score import fraction, summarize


def row(costs, invalid=()):
    return dict(cfg=dict(split="train"), pair_id="test", features=dict.fromkeys(FEATURES, 1),
                runs={s:dict(cpu_ns=n, reasons=["timeout"] if s in invalid else [],
                             service_per_s=dict.fromkeys(("tx","rx","app","sata"),1),
                             p95_ns=dict.fromkeys(("tx","rx","app","sata"),1), unmet={})
                      for s,n in zip(STAGES, costs, strict=True)})


class PolicyTest(unittest.TestCase):
    def test_isolation(self):
        seen_families, seen_seeds, seen_hashes = set(), set(), set()
        for split in SPLITS:
            families = set(PLAN[split]["families"])
            seeds = {s for pair in PLAN[split]["seeds"] for s in pair}
            self.assertFalse(seen_families & families)
            self.assertFalse(seen_seeds & seeds)
            seen_families.update(families)
            seen_seeds.update(seeds)
            hashes = set()
            rows = [{"cfg":c} for c in grid(split)]
            self.assertEqual(len(fraction(rows,1))*4, len(rows))
            for r in rows:
                c = r["cfg"]
                scale, holes, disk, fault = c["condition"]
                h = {digest(demand(c["family"], s, c["phase_ns"], scale, disk)) for s in c["seeds"]}
                self.assertEqual(len(h), 2)
                hashes.update(h)
            self.assertFalse(hashes & seen_hashes)
            seen_hashes.update(hashes)
        self.assertFalse(seen_seeds & set(PLAN["sensitivity"]))

    def test_constraints_before_cpu(self):
        sample = row([1, 200, 300], ["r4"])
        self.assertEqual(fixed_policy([sample]), "c2")  # no common valid row
        self.assertEqual(fixed_policy([sample, row([5,20,30])]), "c1")
        self.assertEqual(target(sample,"c2"), "c1")
        report = summarize([sample], [("r4",None)], "c1")
        self.assertEqual(report["extra_violations"], 1)
        self.assertIsNone(report["saved_pct"])
        self.assertEqual(target(row([99, 101, 100]),"c2"),"tie")
        self.assertEqual(target(row([98, 101, 100]),"c2"),"r4")
        self.assertEqual(target(row([1,2,3],STAGES),"c2"),None)
        self.assertEqual(majority(["r4","c2"]), "tie")

    def test_independent_inputs(self):
        samples = [row([100,100,100]), row([110,90,100])]
        model = fit(samples)
        self.assertEqual(model, fit(samples))
        self.assertEqual(choose(model,None)["tree"], (model["fixed"],"prefix"))
        probe = samples[0]
        before = choose(model,probe["features"])
        probe.update(runs={}, cfg={"split":"test"})
        self.assertEqual(choose(model,probe["features"]),before)
        with self.assertRaises(ValueError):
            fit(samples)

    def test_integer_cut(self):
        tree = grow([({"x":2},"c1"), ({"x":3},"c2")], ["x"], 3)
        self.assertEqual(tree["cut"],2)
        self.assertEqual(vote(tree,{"x":2}),"c1")
        self.assertEqual(vote(tree,{"x":3}),"c2")


if __name__ == "__main__":
    unittest.main()
