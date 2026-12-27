# SPDX-License-Identifier: GPL-3.0-or-later
"""Regression checks for the F6 NAPI contrasts. No live or validation data."""
import json
import unittest
from unittest.mock import patch

from . import f6_napi as n


class TestNapi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = n.run()

    def test_grid(self):
        r = self.data
        self.assertEqual(json.loads(json.dumps(r, allow_nan=False)), r)
        self.assertFalse(r["fit_allowed"] or r["promotion"])
        self.assertEqual((r["dose_B"], r["write_B"]), (524288, 65536))
        self.assertEqual(len({json.dumps(x["case"], sort_keys=True) for x in r["cases"]}), 30)
        self.assertEqual(sum(len(x["results"]) for x in r["cases"]), 180)
        for contrast in r["comparison"].values():
            self.assertEqual(sum(contrast.values()), 30)

    def test_h3_matches_original_replay(self):
        for row in self.data["cases"]:
            if row["case"]["rate"] != 4:
                continue
            x = row["results"]["H3"]
            ref = n.f5.simulate(**row["case"])
            self.assertEqual(x["cpu_busy_ns"], ref["cpu_drained_ns"])
            self.assertEqual(x["dma_ns"], ref["dma_ns"])
            self.assertEqual(len(x["ports"]), len(ref["ports"]))
            for i, p in enumerate(x["ports"]):
                for key in ("irq", "polls", "rx_desc", "tx_desc", "poll_p95_ns"):
                    self.assertEqual(p[key], ref["ports"][f"GE{i}"][key])

    def test_accounting(self):
        for row in self.data["cases"]:
            for x in row["results"].values():
                self.assertEqual(x["network_ns"], x["irq_ns"] + x["napi_ex_probe_ns"]
                                 + x["task_ex_hold_ns"])
                self.assertEqual(x["cpu_busy_ns"], x["network_ns"] + x["probe_ns"]
                                 + x["hold_ns"])
                self.assertLessEqual(x["cpu_busy_ns"] + x["dma_ns"] - x["cpu_dma_overlap_ns"],
                                     x["horizon_ns"] + x["drain_ns"])
                self.assertEqual(x["probe_ns"], 2 * row["case"].get("probe_ns", 0)
                                 * sum(p["polls"] for p in x["ports"]))
                for p in x["ports"]:
                    self.assertLessEqual(p["rx_full"], p["repoll"])
                    self.assertLessEqual(p["repoll"], p["polls"])

    def test_credit_and_exclusions(self):
        c = self.data["comparison"]
        self.assertEqual(c["rx48"], {"tie": 30})
        for name in ("tx32", "rx32"):
            self.assertEqual(c[name], {"tie": 28, "dominated": 2})
        for name in ("timer125", "timer500"):
            self.assertGreater(min(c[name]["dominates"], c[name]["dominated"]), 0)
        self.assertEqual(n._compare({"valid": True}, {"valid": False}), "excluded")

    def test_historical_control(self):
        dev = self.data["development"]
        for layout in ("pair", "single"):
            rx = dev["rx-" + layout]
            self.assertGreater(rx["mae_irq_mib"], rx["best_control_mae_irq_mib"])
            self.assertEqual(len(rx["error_irq_mib"]), 4)
        with patch.object(n, "F1", "f"*64), self.assertRaisesRegex(ValueError, "drift"):
            n._development(self.data["cases"])

    def test_invalid_input(self):
        for option in (dict(policy="other"), dict(masked_ns=-1), dict(driver="other")):
            with self.assertRaises(ValueError):
                n.trial("rx", "single", 4, **option)
