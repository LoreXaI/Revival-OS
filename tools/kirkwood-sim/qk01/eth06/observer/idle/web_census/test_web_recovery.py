# SPDX-License-Identifier: GPL-3.0-or-later
import unittest

from web_recovery import (NOTICE, STRATEGIES, phase, recovery_claim, report,
                          strategy, sweep, trial)


class TestWebRecovery(unittest.TestCase):
    def test_ties(self):
        self.assertEqual([phase(2000, t) for t in (0, 1, 1999, 2000)], [2000, 1999, 1, 2000])
        self.assertEqual(phase(2000, 1980, NOTICE), 20)
        self.assertEqual(phase(2000, 0, NOTICE), NOTICE)

    def test_cost_after_work(self):
        b = sweep(2000, 250)
        self.assertEqual(b["samples_per_300s"], [133, 134])
        self.assertEqual(b["latency_ms"]["max"], 2250)
        self.assertEqual(b["transient_250ms_missed"], 201)
        with self.assertRaises(ValueError):
            sweep(1001, 20)

    def test_nominal(self):
        b = sweep(2000, 0)
        self.assertEqual(b["samples_per_300s"], [150, 150])
        self.assertEqual(b["latency_ms"], dict(n=200, min=10, median=1005, p95=1900, max=2000))
        self.assertEqual(b["stop_no_slack_before_cleanup"], 0)

    def test_stop_not_promised(self):
        self.assertEqual(sweep(5000, 0)["stop_no_slack_before_cleanup"], 1)
        self.assertEqual(sweep(15000, 0)["stop_no_slack_before_cleanup"], 1001)
        self.assertGreater(sweep(2000, 3500)["stop_no_slack_before_cleanup"], 0)

    def test_missed_event(self):
        rows = {s.name: strategy(s, 250) for s in STRATEGIES}
        incumbent = rows["auto-b9"]
        self.assertEqual(rows["event-2"]["no_event_or_lost"], incumbent["no_event_or_lost"])
        self.assertEqual(rows["event-2"]["trial"], incumbent["trial"])
        slow = rows["split-2-2-15"]
        self.assertFalse(slow["periods_within_incumbent_sleep"])
        self.assertEqual(slow["if_event_delivered"]["policy_tls"]["max"], NOTICE)
        self.assertEqual(slow["no_event_or_lost"]["policy_tls"]["latency_ms"]["max"], 15250)
        self.assertIsNone(incumbent["steady_listen_loss_ms"])
        self.assertIsNotNone(rows["event-2-listen"]["steady_listen_loss_ms"])
        self.assertTrue(all(x["steady_https_stall_ms"] is None for x in rows.values()))

    def test_trial(self):
        self.assertEqual(trial(2000, 0, 60000)["window_left_at_retry_ms"]["min"], 56000)
        self.assertEqual(trial(15000, 0, 180000)["window_left_at_retry_ms"]["min"], 163000)
        self.assertGreater(trial(60000, 0, 60000)["no_time_left"], 0)

    def test_claim(self):
        for stop in ({"armed": False}, {"normal": False}, {"locked": True}):
            self.assertEqual(recovery_claim(consumed=2, **stop), ("skip", 2))
        n = 0
        for expected in [1, 2, 3]:
            event, n = recovery_claim(consumed=n)
            self.assertEqual((event, n), ("claim", expected))
        self.assertEqual(recovery_claim(consumed=n), ("exhausted", 3))

    def test_report(self):
        data = report()
        self.assertFalse(data["fit_allowed"])
        self.assertEqual(len(data["auto_variants"]), 21)
        self.assertEqual(data["launcher_loss_unlocked"]["0"]["max"], 15000)
        self.assertEqual(data["managed_child_loss"]["0"]["max"], 1000)


if __name__ == "__main__":
    unittest.main()
