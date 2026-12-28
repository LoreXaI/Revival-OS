# SPDX-License-Identifier: GPL-3.0-or-later
import unittest
from hashlib import sha256

from . import half


def arm(mss, window):
    k = window // (2 * mss)
    residual = window - 2 * k * mss
    stream = ([mss] * k + [-2]) * 2
    if residual:
        stream.extend(
            [mss] * (residual // mss if residual >= mss else 2 * k)
            + [residual % mss, -1]
        )
    stream.extend([mss, 11])
    total = sum(n for n in stream if n > 0)
    return {
        "mss": mss,
        "window_B": window,
        "reads": [{"total_B": total, "stream": stream}] * 10,
    }


class TestHalf(unittest.TestCase):
    def test_matrix(self):
        self.assertEqual(len(set(half.MATRIX)), 11)
        fixed = []
        for m, w in half.MATRIX:
            row = half.score(arm(m, w))
            self.assertEqual(row["half_hits"], 9)
            self.assertEqual(row["cut_hits"], 9)
            if w == 46336:
                fixed.append(row["k"])
        self.assertEqual(fixed, [16, 19, 22])

    def test_flight_and_limits(self):
        def state(**kw):
            return half.limits(1448, 46336, **kw)

        self.assertEqual(state()["goal_segments"], 16)
        self.assertEqual(state(max_window=65535)["goal_segments"], 22)
        self.assertEqual(state(cwnd=31)["cwnd_quota"], 15)
        self.assertEqual(state(cwnd=32)["cwnd_quota"], 16)
        self.assertEqual(state(cwnd=32, flight=24)["cwnd_quota"], 8)
        self.assertEqual(state(cwnd=32, flight=32)["cwnd_quota"], 0)
        self.assertEqual(state(gso_segs=8)["goal_segments"], 8)
        self.assertEqual(state(rtt_us=3072)["auto_segments"], 3)
        self.assertTrue(state(available_B=17376)["chunk_pass"])
        self.assertFalse(state(available_B=17376, divisor=2)["chunk_pass"])

    def test_groups_and_failures(self):
        read = {"stream": [1448, -4, 1448, 1320, -2, 1448], "total_B": 5664}
        self.assertEqual(half.bursts(read, 1448)["first_two"], [1, 2])
        self.assertEqual(half.bursts(read, 1448)["first_short_B"], 4216)
        with self.assertRaises(ValueError):
            half.bursts(dict(read, total_B=20), 1448)
        with self.assertRaises(ValueError):
            half.bursts(dict(read, stream=[1448, -1, -1, 1448]), 1448)

    def test_plan(self):
        pre = (half.HERE / "HALF.md").read_bytes().split(b"\n## Risultati")[0]
        self.assertEqual(sha256(pre).hexdigest(), half.PLAN)
