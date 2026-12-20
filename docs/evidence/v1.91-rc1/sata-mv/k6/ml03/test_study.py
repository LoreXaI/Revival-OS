import unittest
from study import COUNT, TX, PAGE, PERIOD, BLOCK, cases, peak, report, run


class Experiment(unittest.TestCase):
    def test_release(self):
        self.assertEqual(peak([(0,2,7),(2,5,3),(1,3,1)]), 8)
        self.assertEqual(peak([]), 0)
        with self.assertRaises(ValueError):
            peak([(3,1,7)])

    def test_independent(self):
        a,b = (run("none", 40000, 0, 500, 4, arm) for arm in ("copy","pace"))
        self.assertEqual(a["sum_queue_ns"], 0)
        self.assertEqual(a["cpu_ns"], b["cpu_ns"])
        self.assertEqual(a["tx_p99_ns"], b["tx_p99_ns"])
        self.assertEqual(a["disk_p99_ns"][0], b["disk_p99_ns"][0])
        self.assertEqual(b["disk_p99_ns"][1]-a["disk_p99_ns"][1], PERIOD//2)
        self.assertEqual(a["cpu_ns"], (8*(1024+128)+6000)*COUNT)
        self.assertEqual(a["tx_p99_ns"], 12*(1024+128)+6000+2000)

    def test_saturated(self):
        a,b = (run("high", 40000, 0, 500, 4, arm) for arm in ("copy","pace"))
        self.assertEqual(a["cpu_copy_queue_ns"], (64*4608-40000)*COUNT)
        self.assertEqual(b["cpu_copy_queue_ns"], (32*4608-40000)*COUNT)
        self.assertLess(b["tx_p99_ns"], a["tx_p99_ns"])
        self.assertGreater(max(b["disk_p99_ns"]), max(a["disk_p99_ns"]))

    def test_long_hold(self):
        a,b = (run("off", 0, PERIOD*8, 500, 8, arm) for arm in ("copy","loan"))
        self.assertEqual(b["peak_source_B"], 9*8*PAGE)
        self.assertEqual(b["peak_extra_B"], 0)
        self.assertGreater(b["peak_live_B"], a["peak_live_B"])
        self.assertEqual(a["bus_payload_B"]-b["bus_payload_B"], 2*TX*COUNT)
        self.assertEqual(a["grants"]-b["grants"], COUNT)

    def test_complete(self):
        data = list(cases())
        self.assertEqual(report(data)["groups"], 128)
        for group in data:
            for a in group["arms"].values():
                self.assertEqual(a["logical_bytes"], [COUNT*BLOCK]*2+[COUNT*TX])
                self.assertLessEqual(a["ncq_pending_max"], 31)
                self.assertGreaterEqual(a["peak_live_B"], a["peak_source_B"])

    def test_bad_mode(self):
        with self.assertRaises(ValueError):
            run("off", 0, 0, 0, 4, "write")

    def test_cost_crossover(self):
        for profile in ("off", "low", "high"):
            ref = run(profile, 0, 0, 500, 8, "copy")
            threshold = (ref["cpu_ns"]//COUNT-1000)//8
            cheaper = run(profile, 0, 0, threshold-1, 8, "loan")
            dearer = run(profile, 0, 0, threshold+1, 8, "loan")
            self.assertLess(cheaper["cpu_ns"], ref["cpu_ns"])
            self.assertGreater(dearer["cpu_ns"], ref["cpu_ns"])
            self.assertEqual(cheaper["bus_payload_B"], dearer["bus_payload_B"])
