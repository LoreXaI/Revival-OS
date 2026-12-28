# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline G10 regressions. Independent of private data and guest acquisition."""

import unittest

from . import transition as g


def arrivals():
    data = [
        {"edge": g.TARGET + i * 1448, "B": 1448, "wire_ns": (i + 1) * g.SLOT}
        for i in range(15)
    ]
    for t in (16 * g.SLOT, 16000000, 245000000):
        data.append({"edge": g.bridge.HI - 376, "B": 376, "wire_ns": t})
    return data


class TransitionTest(unittest.TestCase):
    def test_matrix(self):
        p = g.plan()
        self.assertEqual(len(p), 36)
        for x, y in zip(p[:18], reversed(p[18:]), strict=True):
            self.assertEqual(dict(x, source=1), y)
            self.assertEqual((x["size"], x["pause_ms"], x["depth"]), (65536, 450, 24))
        self.assertEqual(g.TARGET, 240048)

    def test_boundary(self):
        data = arrivals()
        service, resume, peak = g.replay(data, 8, 35)
        self.assertEqual(resume, g.SLOT + 35000000)
        self.assertEqual(peak, 36306)
        self.assertEqual(service[16], resume + 36306 * 80)
        self.assertTrue(all(service))
        service, _, peak = g.replay(data, 9, 35)
        self.assertEqual(peak, 36912)
        self.assertEqual(service[15:17], [None, None])
        self.assertEqual(service[-1], 245000000 + 466 * 80)

    def test_residual_service(self):
        data = arrivals()
        service, _, _ = g.replay(data, 24, 0)
        self.assertEqual([i for i, t in enumerate(service) if t is None], [0])
        for q in (9, 10, 12, 16, 24):
            service, _, _ = g.replay(data, q, 35)
            self.assertEqual(service.count(None), q - 7)

    def test_guards(self):
        with self.assertRaises(ValueError):
            g.replay(arrivals()[1:], 8, 35)
        with self.assertRaises(ValueError):
            g.replay(arrivals()[::-1], 8, 35)
        with self.assertRaises(ValueError):
            g.report({"schema": "sim07c-transition-witness-v1", "fields": []})
