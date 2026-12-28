# SPDX-License-Identifier: GPL-3.0-or-later
"""Regression tests for the forecast, time windows and control-only recovery."""

from unittest import TestCase

from . import predict
from .archive import read
from .report import DATA, SOURCES, E, closure, report


class Replay(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = report(read(DATA / "archive.json"))

    def test_map(self):
        for mss, budget, expected in (
            (1448, 48640, 46336),
            (1360, 47184, 44880),
            (1200, 46704, 44400),
        ):
            self.assertEqual(predict(mss, 65160, budget, 65536)["dynamic_B"], expected)
            self.assertEqual(predict(mss, 65160, budget + 2, 65536)["dynamic_B"], 65536)
        with self.assertRaises(ValueError):
            predict(1448, 20000, 65536, 65536)
        model = self.result["model"]
        for k, counts in [("all", (41, 62, 66)), ("long", (13, 22, 24))]:
            self.assertEqual(
                tuple(model["edge"][k][x] for x in ("static", "alloc", "n")), counts
            )
        self.assertEqual((model["ack_B"], model["extra_B"]), (10 * 1448, 20 * 1448))
        self.assertEqual(model["conditional"], 30)

    def test_ack_delay(self):
        case = (1360, 50680, 1048576, 1048712)
        self.assertEqual(predict(*case)["dynamic_B"], 1041760)
        self.assertEqual(predict(*case, delay_us=12000)["dynamic_B"], 1017280)
        self.assertEqual(predict(1448, 65160, 557056, 1048712)["dynamic_B"], 556032)

    def test_close(self):
        self.assertEqual(
            {k: v["D"]["n"] for k, v in self.result["http"].items()},
            {"immediate": 36, "on": 14, "off": 0, "drain": 0},
        )
        row = read(E / SOURCES["web"])["web"]["rows"][0]
        self.assertTrue(closure(row))
        row["results"][0]["global_loss_probes"] = 0
        self.assertFalse(closure(row))

    def test_position(self):
        for k, j in (("b04-2", 26), ("g1-3", 21), ("b05-2", 7)):
            r = self.result["delivery"][k]
            self.assertEqual((r["read"], r["remaining"]), (j, 49 - j))
            self.assertGreater(r["to_get_end_ns"], 2_000_000_000)
        h = self.result["history"]
        b = h["b2"]
        self.assertEqual((b["read"], b["remaining"], b["after_sample_B"]), (42, 7, 124))
        self.assertEqual(b["window"]["nas"]["bytes_retrans"], 526 * 1448)
        self.assertEqual(h["reader_first"], {"smb": 8, "tcp": 12})
        self.assertEqual(h["directions"]["rows"], 192)
        self.assertEqual(h["tx"]["probe_without_local_retrans"], 2)
