import json
import unittest
from unittest.mock import patch

from . import observer


class Observer(unittest.TestCase):
    def test_disjoint_intervals_and_clipping(self):
        # The first and last calls straddle the observed window.
        spans = dict(dashboard=[[-5, 5], [5, 15]], health=[[2, 8]])
        parts = list(observer.slices(spans, 0, 10))
        self.assertEqual(parts, [(0, 2, 10, 0), (2, 5, 10, 6), (5, 8, 10, 6), (8, 10, 10, 0)])
        self.assertEqual(observer.demand(parts, ns_per_request=2), 4)
        self.assertEqual(observer.demand(parts, dashboard_pct=50, health_pct=50), 8)
        self.assertEqual(observer.demand(parts), 0)

    def test_boundaries(self):
        spans = dict(dashboard=[[-1, 0], [100, 110]], health=[])
        w = observer.window(spans, 0, 100)
        self.assertEqual(w["neither_ns"], 100)
        self.assertEqual(set(w["hypothetical_cpu_ns"].values()), {0})
        for bad in ([[3, 3]], [[-10, -20]], [[0, 5], [4, 6]], [[True, 5]]):
            with self.assertRaises(ValueError):
                list(observer.slices(dict(spans, dashboard=bad), 0, 100))

    def test_invalid_budget(self):
        parts = [(0, 10, 10, 10)]
        for opts in (dict(ns_per_request=6), dict(dashboard_pct=60, health_pct=50),
                     dict(ns_per_request=1, health_pct=20), dict(health_pct=-1),
                     dict(dashboard_pct=True)):
            with self.assertRaises(ValueError):
                observer.demand(parts, **opts)

    def test_pins(self):
        with patch.dict(observer.PINS, {"aa.json": "0"*64}):
            with self.assertRaisesRegex(ValueError, "drift"):
                observer.report()

    def test_replay(self):
        report = observer.report()
        self.assertEqual(report, json.loads(json.dumps(report, allow_nan=False)))
        for k in ("fit_allowed", "decision_eligible", "causal"):
            self.assertFalse(report[k])
        self.assertIsNone(report["observed_gap_cpu_ns"])
        self.assertTrue(all(v is None for v in report["observed_cpu_ns"].values()))
        self.assertEqual(len(report["noisy"]), 6)
        rows = report["windows"]
        self.assertEqual(len(rows), 12)
        self.assertEqual(sum(r["get"]["both_ns"] for r in rows), 40_869_476_812)
        for row in rows:
            for part in (row["get"], row["gap_4_5"]):
                exposed = part["duration_ns"] - part["neither_ns"]
                self.assertEqual(exposed, sum(part[k] for k in ("dashboard_only_ns", "health_only_ns", "both_ns")))
                self.assertTrue(all(0 <= v <= exposed for v in part["hypothetical_cpu_ns"].values()))

    def test_pair_05(self):
        result = observer.report()
        a, b = result["windows"][8:10]
        self.assertEqual(a["read_5_6_start_from_sink_4_ns"], [-74715611, 1396625])
        self.assertEqual(b["read_5_6_start_from_sink_4_ns"], [-77229558, 1286193])
        self.assertEqual(b["gap_4_5"]["neither_ns"] + b["gap_4_5"]["dashboard_only_ns"], 0)
        self.assertEqual(b["gap_4_5"]["both_ns"], 2699852155)
        delta = result["second_minus_first"][4]
        self.assertEqual(delta["retrans"], [0, 0])
        self.assertEqual(delta["observed_ticks"], dict(
            busy=155, worker=3, other_busy_est=152, system=155, worker_system=21, other_system_est=134))
        self.assertEqual(delta["gap_4_5_ns"], 1169770965)
        self.assertAlmostEqual(delta["gap_fraction_of_get_delta"], 0.82846, places=5)
        get = delta["hypothetical_cpu_ns"]["get"]
        self.assertEqual((get["zero"], get["fixed"], get["joint"]), (0, 61829953, 372330263))
        self.assertIsNone(observer.pair(a, a)["gap_fraction_of_get_delta"])
