# SPDX-License-Identifier: GPL-3.0-or-later
import json
import unittest

from .tcp import (LOADS, PATHS, PRICES, PULSE, STEP, STEPS, WRITE, demand, report, rx_event,
                  simulate, summarize, tx_event)


class TestFeedback(unittest.TestCase):
    def test_timer_and_feedback_direction(self):
        # Equality is unresolved, so only a strict earlier expiry counts.
        self.assertFalse(rx_event(2800)["repeat"])
        self.assertTrue(rx_event(2801)["dsack"])
        self.assertFalse(rx_event(2801)["ack_from_copy"])
        self.assertTrue(rx_event(4000)["ack_from_copy"])
        self.assertFalse(rx_event(4000, 1)["repeat"])

    def test_gap_is_not_recovery(self):
        self.assertFalse(tx_event(10000, "tx_ordered", False)["hole"])
        r = tx_event(1000, "tx_reorder", False)
        self.assertTrue(r["hole"])
        self.assertFalse(r["repeat"])
        self.assertTrue(tx_event(2000, "tx_reorder", False)["repeat"])
        self.assertTrue(tx_event(0, "tx_loss", True)["repeat"])

    def test_accounting(self):
        doc = report()
        json.dumps(doc, allow_nan=False)
        self.assertFalse(doc["fit_allowed"])
        self.assertEqual(len(doc["rows"]), len(LOADS) * (4*len(PATHS)+6))
        for case in doc["rows"]:
            path, load, price = case["path"], case["load"], case["price"]
            self.assertIn(price, PRICES)
            rows = simulate(path, load, price, pulse=case["pulse"], damp=case["damp"])
            pending = 0.
            for row in rows:
                self.assertAlmostEqual(row["recovery_us"], pending)
                self.assertLessEqual(row["busy_us"], STEP + 1e-8)
                self.assertAlmostEqual(row["wait_us"] + row["demand_us"],
                                       row["busy_us"] + row["end_us"])
                pending = row["repeat"] * doc["nominal_recovery_us"][path[:2]] * price
            self.assertEqual(pending, case["terminal_recovery_us"])
            self.assertEqual(case["before_pulse"], 0)
            self.assertIsNone(case["holes" if path.startswith("rx") else "dsack"])
            self.assertEqual(case["events"], case["during_pulse"] + case["after_pulse"])
            if case["late_events"] == 8 and not case["damp"]:
                self.assertAlmostEqual(case["late_drift_us_step"], pending-(1-load)*STEP)
            for key, offered in (("smb_B", STEPS), ("tcp_B", sum(r["rate"] for r in rows))):
                self.assertLessEqual(sum(r[key] for r in rows), offered * WRITE + 1e-8)
            if path in ("rx_one", "tx_ordered"):
                self.assertEqual(case["events"], 0)
            if not case["pulse"]:
                self.assertEqual(case["events"], int(path == "tx_loss"))
            self.assertEqual(sum(r["pulse_us"] for r in rows), case["pulse"]*3000*len(PULSE))

    def test_incremental_effects(self):
        for path in ("rx", "tx_reorder"):
            self.assertEqual(summarize(simulate(path, .95, 1))["queue_end_us"], 0)
            a, b = [summarize(simulate(path, .999, p)) for p in (0, 8)]
            self.assertLess(a["late_drift_us_step"], 0)
            self.assertGreater(b["late_drift_us_step"], 0)
            self.assertGreater(a["smb_useful_MiB"], b["smb_useful_MiB"])
        d = summarize(simulate("tx_reorder", .999, 8, damp=True))
        self.assertLess(d["queue_end_us"], b["queue_end_us"])
        self.assertLess(d["tcp_offered_MiB"], b["tcp_offered_MiB"])

    def test_offer_cut(self):
        rows = report()["trim"]
        self.assertEqual(sum(r["phases"] for r in rows), 448)
        self.assertEqual(sum(r["phases"] for r in rows if r["gain_possible"]), 128)
        self.assertTrue(all(r["combined_delta_MiB"]["max"] < 0 for r in rows))
        run = simulate("rx", .999, 8, omit=2, phase=9)
        ref = simulate("rx", .999, 8)
        self.assertEqual([r["i"] for r in run if not r["rate"]], [9, 41])
        for r, b in zip(run, ref):
            if not r["rate"]:
                self.assertFalse(r["repeat"])
            # CPU budget released = one new RX write. Earlier recoveries remain due.
            self.assertAlmostEqual(b["demand_us"] - b["recovery_us"]
                                   - r["demand_us"] + r["recovery_us"],
                                   (1-r["rate"]) * demand("rx", WRITE))

    def test_reject_out_of_scope(self):
        for args in (("rx", .99, 1, True), ("unknown", .99, 1, False),
                     ("rx", 1.1, 1, False), ("tx_loss", .95, -1, False)):
            with self.assertRaises(ValueError):
                simulate(*args[:3], damp=args[3])
