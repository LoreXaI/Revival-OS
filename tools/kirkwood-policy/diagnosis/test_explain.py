"""Diagnostic tests on synthetic rows. No simulator or fit."""
from fractions import Fraction
from pathlib import Path
import tempfile
import unittest

import explain as e


def fixture(c1, *, late=False, x=1):
    return dict(trace_hash=str(c1), features=dict.fromkeys(e.FEATURES,x),
                runs={s:dict(cpu_ns=cost,reasons=["late_rx"] if late and s=="c1" else [])
                      for s,cost in (("r4",110),("c1",c1),("c2",100))})


class TestDiagnostic(unittest.TestCase):
    def test_isolated_whitelist(self):
        self.assertEqual(set(e.PINS), {"train.jsonl","validation.jsonl","model.json"})
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            with self.assertRaisesRegex(ValueError,"unapproved"):
                e.checked(root,"other.jsonl")
            (root/"train.jsonl").write_text("corrupt")
            with self.assertRaisesRegex(ValueError,"digest"):
                e.checked(root,"train.jsonl")
            (root/"validation.jsonl").symlink_to(root/"train.jsonl")
            with self.assertRaisesRegex(ValueError,"symlink"):
                e.checked(root,"validation.jsonl")

    def test_constraint_is_applied_after_work_conservation(self):
        row = fixture(80,late=True)
        self.assertEqual(e.margin(row,False),20)
        self.assertEqual(e.margin(row,True),0)
        self.assertEqual(list(e.margins([row]))[0]["violating_best"],1)

    def test_equivalent_inputs_need_one_action(self):
        rows = [fixture(80),fixture(140),fixture(90,x=2)]
        cells = list(e.buckets(rows,e.FEATURES))
        self.assertEqual(len(cells),2)
        self.assertEqual(e.bound(rows,cells)["constrained_pct"],Fraction(10,3))
        self.assertEqual(sum(e.margin(r) for r in rows),30)
        self.assertEqual(cells[0]["constrained"],"c2")
        self.assertTrue(cells[0]["conflicting_winners"])

    def test_thresholds_and_forced_violation(self):
        rows = [fixture(80,late=True)]
        votes = [("R","c1",1,2,0,0)]
        self.assertEqual(e.actions(rows,votes,67,"policy")["changed"],0)
        self.assertEqual(e.actions(rows,votes,66,"policy")["violations"],1)
        abstain = [("L","tie",3,0,0,0)]
        forced = e.actions(rows,abstain,0,"c1")
        self.assertEqual(forced["raw_pct"],20)
        self.assertIsNone(forced["saved_pct"])
        self.assertEqual(forced["violations"],1)
        self.assertEqual(e.actions(rows,abstain,0,"policy")["coverage_pct"],0)

    def test_ood_and_strict_threshold(self):
        rows = [fixture(99)]
        cells = list(e.support(rows,[fixture(80,x=20)]))
        self.assertEqual(cells[0]["outside_ranges"],1)
        self.assertEqual(cells[0]["matched_rows"],0)
        margin_curve = list(e.hindsight(rows))
        self.assertEqual(next(r for r in margin_curve if r["threshold_pct"]==1)["active"],0)


if __name__=="__main__":
    unittest.main()
