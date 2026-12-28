# SPDX-License-Identifier: GPL-3.0-or-later
"""Public, deterministic checks. No external binaries or guests."""
import json
import unittest

from . import web


class Web(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(web.PUBLIC.read_bytes())

    def test_closed(self):
        report = web.report(self.data)
        for key, n, retrans, combined in (
            ("immediate", 40, 36, 4), ("drain", 40, 0, 0),
            ("on", 16, 14, 2), ("off", 16, 0, 14),
        ):
            summary = report["closure"][key]
            self.assertEqual(summary["clean"], n)
            self.assertEqual(summary["n"], n)
            self.assertEqual(summary["piggyback"], combined)
            self.assertEqual(summary["repeat_B"], 0)
            self.assertEqual(summary["rto"], 0)
            for k in ("retrans", "probes", "after_body"):
                self.assertEqual(summary[k], retrans)
        for series in report["service"].values():
            for method, result in series.items():
                self.assertFalse(result["service"])
                self.assertEqual(result["n"], 4)
                self.assertEqual(result["half_waits"], method.endswith("_nb"))
                self.assertTrue(result["controls"]["client_ms"])
                self.assertFalse(all(result["controls"].values()))
                self.assertLess(abs(result["change_pct"]["MiB_s"]), 1)

    def test_delay_is_after_content(self):
        for d in self.data.values():
            for row in d["rows"]:
                t, r = row["results"]
                self.assertEqual(t["retrans"], t["global_loss_probes"])
                self.assertEqual(t["end_retrans"], 0)
                self.assertEqual(r["retrans"], 0)
                self.assertEqual(t["retrans"], int(r["drain"] - r["elapsed_ns"] > 200_000_000))
                if t["retrans"]:
                    self.assertGreater(web.measure(row)["fin_minus_ack_ms"], 200)
                    self.assertEqual(row["wire"]["fin_body_B"], 0)

    def test_reject_incomplete_or_unpaired(self):
        rows = self.data["web"]["rows"]
        item = rows.pop()
        with self.assertRaises(ValueError):
            web.report(self.data)
        rows.append(item)
        rows[1], rows[2] = rows[2], rows[1]
        with self.assertRaises(ValueError):
            web.report(self.data)

    def test_reject_mutations(self):
        row = self.data["web-fin"]["rows"][40]
        for src, key in (
            (row["wire"], "fin_seq"),
            (row["wire"], "response_B"),
            (row["results"][0], "back"),
            (row["results"][0], "tso"),
            (row["results"][0], "waits"),
            (row["results"][1], "elapsed_ns"),
        ):
            with self.subTest(key=key):
                src[key] += 1
                with self.assertRaises(ValueError):
                    web.measure(row)
                src[key] -= 1

    def test_error_removes_pair_only(self):
        self.data["web"]["rows"][2]["results"][1]["rx_fifo"] += 1
        report = web.report(self.data)
        self.assertEqual(report["service"]["immediate"]["pread"]["n"], 3)
        self.assertEqual(report["closure"]["immediate"]["n"], 40)
        self.assertEqual(report["closure"]["immediate"]["clean"], 39)
