# SPDX-License-Identifier: GPL-3.0-or-later
import json
import unittest
from hashlib import sha256

from . import credit as g


def fixture(src=0, scenario="small-wait"):
    origin = 3 * g.SIZE
    ends = [
        100 * i + (150 if i >= 4 and scenario.endswith("wait") else 0)
        for i in range(1, 13)
    ]
    return {
        "source": src,
        "scenario": scenario,
        "syn": [[65535, 5], [20000, 2]],
        "acks": [
            [1, 2, origin, 362],
            [5, 6, origin + 1448, 0],
            [11, 12, origin + 1448, 100],
        ],
        "copies": [[origin, origin + 1448, 3, 4, 5, 6]],
        "rcvbuf": 32768,
        "dsack": 1,
        "ooo": 0,
        "probes": 1,
        "first_ns": 50,
        "ends": ends,
        "slept_ns": ends[3] - 400,
        "rto": [0, 0],
        "rx_errors": [[0] * 4, [0] * 4],
    }


class CreditTest(unittest.TestCase):
    def test_instrument(self):
        for order, pin in (
            (
                g.ORDER,
                "76136f54632bd473a0d7fcebe9c566fb143bc6b17571f146433eb083440bf5b8",
            ),
            (
                g.ORDER5,
                "ecf277a9b7ecb100ce13cfe522c29c99e2a46017ee1db3f59b7fb78ea4f3b986",
            ),
        ):
            self.assertEqual(sha256(g.instrument(order).encode()).hexdigest(), pin)

    def test_scale(self):
        self.assertEqual(g.scale(bytes([2, 4, 5, 180, 1, 3, 3, 2, 0])), 2)
        self.assertEqual(g.scale(bytes([3, 3, 0])), 0)
        self.assertIsNone(g.scale(bytes([1, 0, 3, 3, 2])))
        for bad in ([3, 2], [3, 3, 15], [3], [3, 3, 1, 3, 3, 2]):
            with self.assertRaises(ValueError):
                g.scale(bytes(bad))

    def test_credit(self):
        c = fixture()
        r = g.assess(c)
        e = r["copies"][0]
        self.assertEqual(e["window_B"], 1448)
        self.assertTrue(e["right_edge"] and e["before_zero"] and e["dsack_after"])
        self.assertFalse(e["write_edge"])
        self.assertEqual(r["residual_ns"], 100)
        self.assertEqual(r["reopen_ns"], 6)
        self.assertEqual(r["reopen_B"], 400)
        c["syn"][0][1] = None
        self.assertFalse(g.assess(c)["copies"][0]["right_edge"])
        c["rto"][1] = 1
        self.assertFalse(g.assess(c)["clean"])
        c["acks"].reverse()
        with self.assertRaises(ValueError):
            g.assess(c)

    def test_reports(self):
        for order, report in ((g.ORDER, g.report), (g.ORDER5, g.report5)):
            cases = [fixture(src, s) for src in (0, 1) for s in order]
            d = {
                "schema": "sim07c-credit-witness-v1",
                "origin": "fixture",
                "cases": cases,
            }
            cases[0]["copies"] = []
            r = report(d)
            json.dumps(r, allow_nan=False)
            self.assertEqual(r["retx"], len(cases) - 1)
            self.assertEqual(r["at_right_edge"], len(order) - 1)
            if order == g.ORDER5:
                self.assertEqual(len(r["triplets"]), 4)
                self.assertIsNone(r["triplets"][0]["copy_increasing"])
                self.assertFalse(r["triplets"][1]["zero_increasing"])
            cases.pop()
            with self.assertRaises(ValueError):
                report(d)
