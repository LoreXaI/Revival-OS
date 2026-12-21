"""Control the counterfactual and the prospective design independently of QD2."""
import unittest

from . import native, native_plan


class NativeTest(unittest.TestCase):
    def test_native_inputs(self):
        points = native.observations()
        self.assertEqual(len(points), 3)
        for p in points:
            self.assertTrue(42000 < p["scalar_ns"] < 51000)
            self.assertTrue(35000 < p["dma"]["wall_ns"] < 37000)
        n, y = native.historical()
        self.assertEqual([n["delta_ns"], y["delta_ns"]], [542210, 383080])
        self.assertEqual(n["submitted"], [None, None])
        self.assertEqual(y["submitted"], [0, 1024])

    def test_real_check(self):
        rows = native.native_check()
        self.assertEqual([r["busy_ticks"] for r in rows], [8]*4)
        self.assertEqual([r["multi_delta"] for r in rows],
                         [None, [1024, 1024, 4194304], None, [0, 0, 0]])
        self.assertEqual([r["bypass"] for r in rows], [0, 0, 1024, 1024])

    def test_wait_and_scan(self):
        for p in native.observations():
            def case(spin, scan=4000):
                return native.bounds(p, 150, 10, scan, 8000, 0, spin, 2048)
            free, busy, extra = case(0), case(100), case(0, 8000)
            self.assertGreater(free["device_overlap_budget_ns"], 0)
            self.assertEqual(busy["device_overlap_budget_ns"], 0)
            self.assertEqual(busy["dma_charged_ns"], busy["dma_serial_ns"])
            self.assertEqual(free["dma_serial_ns"], busy["dma_serial_ns"])
            self.assertEqual(free["native_units"], busy["native_units"])
            self.assertLess(busy["dma_units"], free["dma_units"])
            for name in ("native_ns", "dma_charged_ns", "dma_serial_ns"):
                self.assertEqual(extra[name] - free[name], 4000)

    def test_sensitivity(self):
        doc = native.evaluate()
        self.assertFalse(doc["fit_allowed"] or doc["promotion"])
        self.assertEqual(sum(r["scenarios"] for r in doc["sensitivity"]), 1296)
        for row in doc["sensitivity"]:
            self.assertLess(row["min_pct"], 0)
            self.assertGreater(row["max_pct"], 0)

    def test_plan(self):
        doc = native_plan.plan()
        self.assertFalse(doc["authorized"] or doc["candidate_change"] or doc["qd2"])
        rows = doc["primary"]["trials"]
        self.assertEqual(len(set(x["id"] for x in rows)), 8)
        for i in range(1, 5):
            pair = [r for r in rows if r["pair"] == i]
            self.assertEqual({r["arm"] for r in pair}, {"xor_blocks", "dma0_qd1"})
        self.assertEqual(sum(r["position"] for r in rows if r["arm"] == "xor_blocks"), 6)
        self.assertTrue(doc["md_confirmation"]["required"])
