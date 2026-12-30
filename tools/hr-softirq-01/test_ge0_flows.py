# SPDX-License-Identifier: GPL-3.0-or-later
import json
from pathlib import Path
import unittest

import ge0_flows as flow


ROOT = Path(__file__).resolve().parents[2] / 'wiki/docs/testing/evidence/hr-softirq-01/ge0-v1'


class GE0(unittest.TestCase):
    def setUp(self):
        self.rows = json.loads((ROOT / "samples.json").read_bytes())
        self.bi = next(r for r in self.rows if r["name"].endswith("bi-01"))
        self.a = self.bi["endpoints"]["ge0"]["rx"]

    def test_published(self):
        self.assertEqual(flow.reduce_samples(self.rows), json.loads((ROOT/"report.json").read_bytes()))

    def test_payload_and_clock(self):
        self.a["tcp"]["bytes_received"] -= 1
        with self.assertRaisesRegex(ValueError, "payload"):
            flow.replay(self.bi)
        self.a["tcp"]["bytes_received"] += 1
        self.a["mib_ns"][1] = self.a["mib_ns"][0]
        with self.assertRaisesRegex(ValueError, "clock"):
            flow.replay(self.bi)

    def test_never_compare_host_clocks(self):
        expected = flow.replay(self.bi)
        for endpoint in self.bi["endpoints"]["ge0"].values():
            for field in ("mib_ns", "ns"):
                endpoint[field] = [t+10**13 for t in endpoint[field]]
        self.assertEqual(expected, flow.replay(self.bi))

    def test_disjoint(self):
        for field in ("mib_ns", "ns"):
            self.a[field] = [t+10**13 for t in self.a[field]]
        with self.assertRaisesRegex(ValueError, "concurrent"):
            flow.replay(self.bi)

    def test_missing_role(self):
        del self.bi["endpoints"]["ryzen"]["tx"]
        with self.assertRaisesRegex(ValueError, "roles"):
            flow.replay(self.bi)

    def test_denied(self):
        self.a["verified"] = 1
        with self.assertRaisesRegex(ValueError, "FULL"):
            flow.replay(self.bi)

    def test_duplicate(self):
        with self.assertRaisesRegex(ValueError, "duplicate"):
            flow.reduce_samples([self.bi, self.bi])
