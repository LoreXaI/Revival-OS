# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic regressions without boot, private data or instrumented imports."""

import unittest
from hashlib import sha256

from . import pressure as g


def fixture(name):
    c = g.case(0, name)
    lo = 3 * g.FULL
    rows = []
    for i in range(90):
        t = i * g.SLOT
        service = t + g.SLOT
        out = service
        if name == "mixed" and i in (4, 44):
            service = out = None
        if name == "o4" and i == 4:
            out = 9 * g.SLOT + 1
        rows.append([t, t, service, out, lo + i * g.MSS, g.MSS, []])
    copies = {"o4": [4], "mixed": [4, 44, 44]}.get(name, [])
    for j, i in enumerate(copies):
        t = (90 + j) * g.SLOT
        out = None if j == 1 else t + g.SLOT
        rows.append([t, t, t + g.SLOT, out, lo + i * g.MSS, g.MSS, []])
    t = 94 * g.SLOT
    rows.append([t, t, None, t, 5 * g.FULL, 0, []])
    return {
        "case": c,
        "rows": rows,
        "drops": 3 if name == "mixed" else 0,
        "cross_served": 0,
        "cross_drop": 0,
        "retx": len(copies),
        "repeated_B": len(copies) * g.MSS,
        "ooo": 4 if copies else 0,
        "reord_seen": 0,
        "dsack": int(name == "o4"),
        "dsack_packets": int(name == "o4"),
        "rto": int(name == "mixed"),
        "rx_rto": 0,
        "probes": 0,
        "late_ns": 0,
        "errors": [[0] * 4, [0] * 4],
        "first4": 35,
        "ends": list(range(10, 130, 10)),
    }


class PressureTest(unittest.TestCase):
    def test_order_and_endpoint(self):
        self.assertEqual(
            sha256(g.instrument().encode()).hexdigest(),
            "53e65125b097ef582f0a5fce13a5ca544e1955c86a3da3c374106c052e88548e",
        )
        for second, n in [(False, 46), (True, 26)]:
            plan = g.plan(second)
            self.assertEqual(len(plan), n)
            for x, y in zip(plan[: n // 2], reversed(plan[n // 2 :]), strict=True):
                self.assertEqual(dict(x, source=1), y)
        self.assertFalse(any(c["pause_ms"] for c in g.plan(True)))
        self.assertEqual(len(g.pulse("pair256")), len(g.pulse("single256")))
        self.assertEqual(g.pulse("pair32")[16], 31)

    def test_original_and_duplicate(self):
        self.assertIsNone(g.reduce_case(fixture("start"))["first_fill"])
        r = g.reduce_case(fixture("o4"))
        self.assertEqual(r["first_fill"], "original")
        self.assertEqual(r["delivered_duplicate_B"], 1448)
        self.assertEqual(r["lost_first"], 0)
        self.assertFalse(r["joint"])

    def test_lost_copy(self):
        x = fixture("mixed")
        r = g.reduce_case(x)
        self.assertEqual(
            (r["first_fill"], r["lost_first"], r["lost_copies"]), ("copy", 2, 1)
        )
        self.assertEqual(r["delivered_duplicate_B"], 0)
        self.assertTrue(r["joint"])
        self.assertFalse(r["exact_counts"])
        for k, v in (
            ("ooo", 0),
            ("dsack", 1),
            ("reord_seen", 1),
            ("rto", 2),
            ("rx_rto", 1),
        ):
            self.assertFalse(g.reduce_case(dict(x, **{k: v}))["joint"])
        for k in ("retx", "drops", "repeated_B", "cross_drop"):
            with self.assertRaises(ValueError):
                g.reduce_case(dict(x, **{k: 45}))

    def test_queue(self):
        c = g.case(0, "d8")
        data = []
        for i in range(45):
            # First four run alone, seven simultaneous arrivals still fit.
            delay = 0 if i < 4 else min(i - 3, 7)
            data.append(
                {
                    "wire_ns": i * g.SLOT,
                    "edge": 3 * g.FULL + i * g.MSS,
                    "B": g.MSS,
                    "service_ns": (i + 1 + delay) * g.SLOT,
                }
            )
        self.assertEqual(g.replay(c, data), ([], list(range(11, 20)), 7 * g.SLOT))
        data[-1]["service_ns"] += 1
        with self.assertRaises(ValueError):
            g.replay(c, data)

    def test_invalid_witness(self):
        with self.assertRaises(ValueError):
            g.report(
                {
                    "schema": "sim07c-pressure-witness-v1",
                    "fields": g.EVENTS,
                    "series": [],
                }
            )
        for i in (0, -1):
            x = fixture("start")
            x["rows"].pop(i)
            with self.assertRaises(ValueError):
                g.reduce_case(x)
