# SPDX-License-Identifier: GPL-3.0-or-later
import unittest
from dataclasses import replace

from . import continuity as ml


class ContinuityTests(unittest.TestCase):
    def setUp(self):
        self.rows = list(ml.samples())
        self.first = self.rows[0].boot
        self.train = [r for r in self.rows if r.boot == self.first]
        self.test = [r for r in self.rows if r.boot != self.first]

    def test_group_integrity(self):
        self.assertEqual(len(self.rows), 56)
        self.assertEqual(len({(r.boot, r.run, r.mib) for r in self.rows}), 56)
        self.assertEqual(sorted({r.mib for r in self.train}), list(range(32, 256, 16)))
        self.assertEqual(len(self.train), len(self.test))
        with self.assertRaises(ValueError):
            ml.compare(self.train[:-1], [self.train[-1]])
        with self.assertRaises(ValueError):
            ml.compare([], self.test)

    def test_independent_splits(self):
        out = ml.compare(self.train, self.test)
        altered = [replace(r, deficit=not r.deficit, free=0, inactive=0) for r in self.test]
        self.assertEqual(out["rule_c"], ml.compare(self.train, altered)["rule_c"])
        self.assertEqual(out["rule_c"], ml.compare(self.train[::-1], self.test)["rule_c"])
        self.assertLessEqual(out["splits"], 3)
        self.assertNotIn("mib", ml.CUTS)
        self.assertNotIn("deficit", ml.CUTS)

    def test_labels_and_cost(self):
        summary = ml.evaluate()
        self.assertFalse(summary["prospective"])
        self.assertFalse(summary["causal"])
        self.assertFalse(summary["keep_hypothesis"])
        for fold in summary["folds"]:
            self.assertEqual(fold["rule_c"], "(free < 4096 ? 1 : 0)")
            scores = fold["test_scores"]
            self.assertEqual(scores["tree"], scores["cushion"])
            self.assertEqual(scores["persistence"]["missed"], 2)
            for s in scores.values():
                self.assertEqual(s["errors"], s["missed"]+s["false_alarm"])

    def test_no_equivalence_assumed_off_trace(self):
        _, _, tree = ml.fit(self.train)
        high_free_and_bad_previous = replace(self.rows[0], free=8192, previous=0)
        self.assertFalse(ml.predict(tree, high_free_and_bad_previous))
        self.assertTrue(high_free_and_bad_previous.previous < 32)
