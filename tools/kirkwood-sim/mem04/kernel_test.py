# SPDX-License-Identifier: GPL-3.0-or-later
"""Run with python3 -B -m unittest mem04.kernel_test. No boot."""

import unittest

from . import kernel


def lines():
    edge = [
        "M4Q 44800 50944 0 14480 46336 65160 65160 10 0 4294967295 0 6 5",
        *(f"M4S {i * 2896} 2896 3664 2896 288 320 1 2" for i in range(5)),
        "M4S 14480 31856 32624 31856 288 320 2 0",
    ]
    return [
        "M4H 0 7 1 1",
        "M4R 1 65536 46336 1 31856 1448 -11 46336",
        *edge,
        *edge,
        "M4R 2 19200 0 1 31856 1448 -11 -11",
        *edge,
        *edge,
    ]


class Probe(unittest.TestCase):
    def test_partial_and_eagain(self):
        (session,) = kernel.parse(lines())
        self.assertEqual(kernel.reason(session["partial"]), "sndbuf")
        self.assertEqual(session["eagain"]["ret"], -11)
        self.assertEqual(session["partial"]["before"], session["eagain"]["before"])
        self.assertEqual(session["partial"]["before"]["pending"][0]["len"], 31856)
        self.assertEqual(len(kernel.plan()), 29)

    def test_gate_order(self):
        (session,) = kernel.parse(lines())
        event = session["partial"]
        event["before"]["effective"] = 16384
        self.assertEqual(kernel.reason(event), "sndbuf+lowat")
        event["before"]["sndbuf"] = 65536
        self.assertEqual(kernel.reason(event), "lowat")
        event["before"]["effective"] = 32768
        with self.assertRaises(ValueError):
            kernel.reason(event)

    def test_absence_torn_and_overflow(self):
        self.assertIsNone(kernel.parse(["M4H 0 4 0 0"])[0]["partial"])
        for bad in (lines()[:-1], [x.replace(" 6 5", " 513 5") for x in lines()]):
            with self.assertRaises(ValueError):
                kernel.parse(bad)

    def test_ledger(self):
        for key in ["queued", "nxt", "una", "write"]:
            (session,) = kernel.parse(lines())
            edge = session["partial"]["before"]
            edge[key] += 1
            with self.assertRaises(ValueError):
                kernel.balance(edge)
