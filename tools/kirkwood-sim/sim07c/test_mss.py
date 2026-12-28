# SPDX-License-Identifier: GPL-3.0-or-later
import json
import unittest
from hashlib import sha256

from . import mss as g


def witness(c):
    size = c["mss"]
    full, last = divmod(g.SIZE, size)
    hist = {str(size): full * g.BLOCKS}
    if last:
        hist[str(last)] = g.BLOCKS
    tail = last or size
    end = g.SIZE * 4
    hold = c["mode"] == "hold"
    wait = c["scenario"].endswith("wait")
    pending = []
    copies = []
    acks = [[1, 2, end - tail, 4096]]
    if hold:
        pending = [[end - tail, tail]]
        acks.append([4, 60000004, end, 4096])
        copies.append([end - tail, end, 3, 5, 6, 7])
        hist[str(tail)] += 1
    return {
        "source": c["source"],
        "scenario": c["scenario"],
        "mss": size,
        "advertised": size + 12,
        "syn": [[65535, 0], [65535, 0]],
        "payload_hist": hist,
        "acks": acks,
        "copies": copies,
        "pending": pending,
        "dsack": int(hold),
        "probes": int(hold),
        "ooo": 0,
        "rto": [0, 0],
        "rcvbuf": 32768,
        "rx_errors": [[0] * 4, [0] * 4],
        "slept_ns": int(wait),
        "first_ns": 1,
        "ends": [100 * i for i in range(1, g.BLOCKS + 1)],
    }


class MSS(unittest.TestCase):
    def test_instrument(self):
        self.assertEqual(len(g.ORDER), 36)
        self.assertEqual(len(set(g.ORDER)), 36)
        self.assertEqual(
            sha256(g.instrument().encode()).hexdigest(),
            "f99bfaf5cc2a7ecf589922cb9d021c1317e3ad71dbdb6ef9e251ace3654e1294",
        )
        self.assertEqual(g.digest(g.QK / "eth06/qk_tcp/link.py"), g.LINK)

    def test_scoped_mss(self):
        def original(case, frames, results):
            if results != 1448:
                raise ValueError("MSS")
            if not frames:
                raise ValueError("coverage")
            return case

        summary = g.summaries(original)
        for size in g.MSS:
            case = {"mss": size}
            self.assertEqual(summary(case, [1], size), case)
            with self.assertRaisesRegex(ValueError, "coverage"):
                summary(case, [], size)
            with self.assertRaisesRegex(ValueError, "MSS"):
                summary(case, [1], size - 1)
        with self.assertRaisesRegex(ValueError, "MSS"):
            original(case, [1], 1024)

    def test_tails_and_ambiguity(self):
        d = {
            "schema": "sim07c-mss-witness-v1",
            "origin": "fixture",
            "cases": [witness(c) for c in g.plan()],
        }
        r = g.report(d)
        json.dumps(r, allow_nan=False)
        self.assertEqual(r["clean"], 72)
        self.assertEqual(r["blocks"], 864)
        self.assertEqual(r["hold_one"]["aligned_tail"], 24)
        self.assertEqual(r["hold_one"]["during_hold"], 24)
        self.assertEqual(r["hold_one"]["full"], 8)
        self.assertEqual(r["by_mode"]["wait"]["retx"], 0)
        self.assertIsNone(r["triplets"][0]["zero_increasing"])
        self.assertEqual({row["tail_B"] for row in r["rows"]}, {376, 736, 1024})
        c = d["cases"][2]
        c["acks"][0][3] = 376
        e = g.assess(c)["copies"][0]
        self.assertTrue(e["right_edge"] and e["write_edge"])
        d["cases"].reverse()
        with self.assertRaisesRegex(ValueError, "order"):
            g.report(d)

    def test_bad_evidence(self):
        c = witness(g.plan()[2])
        c["pending"][0][0] += 1
        with self.assertRaisesRegex(ValueError, "data before hold"):
            g.assess(c)
        c = witness(g.plan()[2])
        c["copies"].clear()
        with self.assertRaisesRegex(ValueError, "byte accounting"):
            g.assess(c)
        c = witness(g.plan()[2])
        c["acks"][-1][1] -= 1
        with self.assertRaisesRegex(ValueError, "held ACK"):
            g.assess(c)
