import unittest
from ring_budget import before, peak, pressure, series, scenario, triggered


class Budget(unittest.TestCase):
    def test_clock_fixture(self):
        for step, saved, lost, skipped in ((1, 256, 771, 0), (3, 256, 87, 684), (5, 206, 0, 821)):
            r = series(1027, 256, step, ring=False)
            self.assertEqual((r['writes'], r['discarded'], r['skipped']), (saved, lost, skipped))
            r = series(1027, 256, step)
            self.assertEqual((r['writes'], r['overwritten'], r['skipped']), (saved+lost, lost, skipped))
            self.assertEqual(r['first'], 1+lost*step)
            self.assertLessEqual(r['last'], 1027)

    def test_event_budget(self):
        self.assertEqual(scenario(10**9, 10, 11, 12, 13, 14)['events'], 85)
        self.assertIsNone(series(0, 256)['first'])
        with self.assertRaises(ValueError):
            series(100, 256, 0)

    def test_asymmetric_tail(self):
        for t in range(65):
            self.assertGreaterEqual(before(1024, 2000, t, True), 959)
            self.assertGreaterEqual(before(1024, 2000, 64-t, False), 960)
        self.assertEqual(before(1024, 7, 0, True), 7)
        with self.assertRaises(ValueError):
            before(1024, 0, 65, True)

    def test_trigger(self):
        for circular in (True, False):
            a = triggered(10000, 4096, 50, circular)
            self.assertEqual(a['trigger_saved'], circular)
            self.assertEqual(a['post_saved'], 64 if circular else 0)
            self.assertEqual(a['pre_saved'], 4031 if circular else 4096)

    def test_burst(self):
        self.assertEqual(peak([0, 0, 1, 1, 2], 1), 2)
        self.assertEqual(peak([0, 0, 1, 1, 2], 2), 4)
        with self.assertRaises(ValueError):
            peak([2, 1], 10)

    def test_pressure(self):
        p = pressure(4, 184, 9, 1000000000)
        self.assertEqual(p['logical_B'], 1472)
        self.assertEqual(p['overhead']['a']['cache_ns'], 2*26*25)
        self.assertEqual(p['overhead']['zero']['serial_sum_ppm'], 0)
