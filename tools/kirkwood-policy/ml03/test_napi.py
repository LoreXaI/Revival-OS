"""Small, synthetic contract probes for the four host-only controllers."""
import unittest

from ml02.engine import BASE, GRID, Experiment
from ml03.napi import IDLE_NS, NAMES, SLICE_NS, make


def slot(end, elapsed=1000, tx=64, rx=0, owed=0, **fault):
    state = dict(holes=owed, oom=fault.pop("oom", False))
    delta = dict(tx=tx, rx=rx, refill=rx, returned=64, alloc_errors=0,
                 map_errors=0, drops=0, stalled=0)
    delta.update(fault)
    return dict(time_ns=end-elapsed, end_ns=end, state=state, delta=delta)


class NapiTests(unittest.TestCase):
    def test_tail_expires_and_does_not_peek(self):
        ctrl = make("tail")
        records = [slot(1000), {"end_ns": 2000}, {"end_ns": None}]
        boost = ctrl(records, 1500, BASE)
        self.assertEqual(boost, (128, 64, 64))
        self.assertEqual(ctrl(records, 1600, boost), boost)
        self.assertEqual((ctrl.observed, ctrl.checks), (1, 1))
        records[1] = slot(2000, tx=128)
        self.assertEqual(ctrl(records, 2000, boost), BASE)
        self.assertEqual(ctrl.changes, 2)
        for kwargs in ({"tx": 63}, {"rx": 17}, {"owed": 1}, {"returned": 0}):
            self.assertEqual(make("tail")([slot(1000, **kwargs)], 1000, BASE), BASE)

    def test_rate_hysteresis_and_idle(self):
        ctrl = make("pace")
        records = []
        high = (96, 64, 64)
        credits = BASE
        for n, tx, want in [(1,64,BASE), (2,64,BASE), (3,64,high),
                            (4,4,high), (5,4,BASE)]:
            records.append(slot(1000*n, tx=tx))
            credits = ctrl(records, 1000*n, credits)
            self.assertEqual(credits, want)
        ctrl = make("pace")
        self.assertEqual(ctrl(records[:3], 3000, BASE), high)
        self.assertEqual(ctrl(records[:3], 3000+IDLE_NS, high), BASE)

    def test_debt_tracks_outstanding_slots(self):
        for debt, want in [(0, BASE), (31, (64,64,96)), (32, (64,32,128))]:
            record = slot(1000, tx=0, rx=32, owed=0, refill=32-debt)
            self.assertEqual(make("debt")([record], 1000, BASE), want)

    def test_slice_wall_time_and_hysteresis(self):
        ctrl = make("slice")
        records, credits, now = [], BASE, 0
        for duration, expected in [(SLICE_NS, (64,32,64)),
                                   (SLICE_NS//2, (64,32,64)),
                                   (SLICE_NS//2-1, BASE)]:
            now += duration
            records.append(slot(now, elapsed=duration, rx=32))
            credits = ctrl(records, now, credits)
            self.assertEqual(credits, expected)

    def test_fault_overrides_and_two_clean_callbacks(self):
        for name in NAMES:
            for field in ("oom", "alloc_errors", "map_errors", "drops", "stalled"):
                ctrl = make(name)
                records = [slot(1000, **{field: 1}), slot(2000), slot(3000)]
                self.assertEqual(ctrl(records, 3000, (96,64,64)), BASE)
                self.assertEqual((ctrl.fallbacks, ctrl.checks), (1,0))
                records.append(slot(4000))
                ctrl(records, 4000, BASE)
                self.assertEqual(ctrl.checks, 1)

    def test_invalid_inputs(self):
        with self.assertRaises(ValueError):
            make("other")
        ctrl = make("tail")
        with self.assertRaises(ValueError):
            ctrl([], 0, (512,64,64))
        with self.assertRaises(ValueError):
            ctrl([slot(1000, tx=129)], 1000, BASE)
        with self.assertRaises(ValueError):
            make("tail")([slot(1000), slot(1500)], 2000, BASE)

    def test_finite_burst_replays(self):
        for name in NAMES:
            ctrl = make(name)
            m = Experiment(selector=ctrl).run([(0, "tx", 384)], 1_000_000)
            self.assertEqual(m.status, "success")
            self.assertEqual(m.stats["tx_descriptors"], 384)
            self.assertTrue(all(c in GRID for c in m.used))
            self.assertEqual(m.used[0], BASE)
            self.assertEqual(ctrl.observed, len(m.used)-1)
            if name == "tail":
                self.assertEqual(m.used[1], (128,64,64))


if __name__ == "__main__":
    unittest.main()
