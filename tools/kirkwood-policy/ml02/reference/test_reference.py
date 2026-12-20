# SPDX-License-Identifier: GPL-3.0-or-later
"""Standalone model witnesses, independent of the Linux source checkout."""
import unittest

from .__main__ import BASE, Case, EXPECTED, FIELDS, GRID, cases, replay
from .host import once


def trace(case, credits):
    return [dict(zip(FIELDS, row, strict=True)) for row in replay(case, credits)]


class Witnesses(unittest.TestCase):
    def test_grid(self):
        self.assertEqual(tuple(GRID), EXPECTED)
        self.assertEqual(len(set(EXPECTED)), 384)
        for credits in EXPECTED:
            jobs = list(cases(credits))
            self.assertTrue(all(c.holes + c.rx <= 128 for c in jobs))
            self.assertEqual({c.budget for c in jobs}, {0, 1, 7, 16, 63, 64})

    def test_return_and_completion(self):
        for caller, rx, done in [(64, 8, 8), (7, 16, 7)]:
            first, last = trace(Case(caller, 0, done), (64, rx, 64))
            self.assertEqual((first["ret"], first["rx"], first["refill"]), (caller, done, done))
            self.assertEqual((first["complete"], first["rearm"], first["masked"]), (0, 0, 1))
            self.assertEqual((last["ret"], last["completed"], last["masked"]), (0, 1, 0))
        first = trace(Case(64, 8, 1), (8, 16, 16))[0]
        self.assertEqual((first["rx"], first["work_tx"], first["ret"]), (1, 1, 64))

    def test_zero_needs_another_call(self):
        rows = trace(Case(0, 8, 1, 1), BASE)
        self.assertFalse(any(rows[0][k] for k in ("tx","rx","attempts","ret","complete","rearm")))
        self.assertEqual((rows[1]["tx"], rows[1]["rx"], rows[1]["refill"]), (8, 1, 2))

    def test_raw_wait(self):
        for credit, turn in [(8, 65), (64, 9), (128, 5)]:
            rows = trace(Case(64, 512, 1, raw=1), (credit, 64, 64))
            self.assertTrue(all(r["raw_rx"] and not r["rx"] for r in rows[:-1]))
            self.assertEqual((rows[-1]["turn"], rows[-1]["rx"]), (turn, 1))

    def test_last_attempt_oom_and_missed(self):
        rows = trace(Case(64, 1, 0, 128, fault=16), (24, 24, 16))
        self.assertEqual((rows[0]["attempts"], rows[0]["refill"], rows[0]["timer"]), (16, 15, 1))
        self.assertEqual(sum(r["refill"] for r in rows), 128)
        first, last = trace(Case(64, 1, 1, missed=1), (96, 8, 8))
        self.assertEqual((first["completed"], first["rearm"], first["scheduled"]), (0, 1, 1))
        self.assertEqual((last["completed"], last["scheduled"]), (1, 0))

    def test_source_drift(self):
        for text in ("", "return budget; return budget;"):
            with self.assertRaises(ValueError):
                once(text, "return budget;", "return caller;")
