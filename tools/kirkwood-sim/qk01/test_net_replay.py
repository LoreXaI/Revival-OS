# SPDX-License-Identifier: GPL-3.0-or-later
"""Run from qk01 with python3 -B -m unittest test_net_replay."""
import json
import unittest

if __package__:
    from .net_replay import replay
else:
    from net_replay import replay
from core.timed import Timed


def frame(i, direction="rx", length=1514, t=0):
    return dict(seq=i, t_us=t, direction=direction, length=length, service="nfs")


class Replay(unittest.TestCase):
    def test_equivalent_to_sim05(self):
        rows = [frame(0), frame(1, "tx", 1490, 248), frame(2, t=250),
                frame(3, "tx", 54, 255), frame(4, t=300)]
        m = Timed("c2").run([(x["t_us"]*1000, x["direction"], 1) for x in rows], 1_000_000)
        result = replay(rows)
        got = result["captured"]
        self.assertEqual(got["status"], "success")
        for field in ("irq_eth", "polls", "cpu_irq_ns", "cpu_napi_ns", "refill_attempts"):
            self.assertEqual(got[field], m.stats[field])
        self.assertEqual(got["rx"]["completed"], got["refill_success"])
        self.assertEqual(got["tx"]["completed"], 2)
        self.assertEqual(got["holes"], 0)
        self.assertEqual(got["irq_off_ns"], got["cpu_irq_ns"])
        self.assertFalse(result["feedback"] or result["fit_allowed"])
        self.assertEqual(json.loads(json.dumps(result)), replay(rows))

    def test_duplex_short_and_gap(self):
        rows = [frame(0, "tx", 42), frame(1, "rx", 42), frame(2, "tx", 54)]
        result = replay(rows)
        self.assertEqual(result["short_unpadded"], 3)
        self.assertEqual(result["wire"]["last_offer_ns"], (72*2 + 12)*8)
        self.assertEqual(result["wire"]["tx"]["offered_B"], 96)
        self.assertEqual(result["captured"]["last_offer_ns"], 0)

    def test_rx_timer_overflow(self):
        rows = [frame(i) for i in range(128)] + [frame(128, length=80)]
        result = replay(rows)
        dropped = result["captured"]
        self.assertEqual(dropped["status"], "error")
        self.assertEqual(dropped["rx"]["dropped_B"], 80)
        self.assertEqual(dropped["rx"]["timer_overflow"], 1)
        self.assertEqual(dropped["rx"]["completed"], 128)
        self.assertEqual(dropped["refill_success"], 128)
        self.assertEqual(result["wire"]["rx"]["completed"], 129)
        self.assertEqual(result["wire"]["drops"], 0)

    def test_tx_ring_rejection_after_timer(self):
        rows = [frame(i, "tx") for i in range(512)] + [frame(512, "tx", 76, 1)]
        tx = replay(rows)["captured"]["tx"]
        self.assertEqual(tx["timer_overflow"], 0)
        self.assertEqual(tx["dropped_B"], 76)
        self.assertEqual(tx["admitted_B"], 512*1514)
        self.assertEqual(tx["completed"], 512)
        self.assertEqual(tx["pending"], 0)

    def test_large_virtual_frame_remains_one_observation(self):
        rows = [frame(0, "tx", 8192)]
        result = replay(rows)
        self.assertTrue(result["outside_mtu"])
        self.assertEqual(result["oversize"], 1)
        self.assertEqual(result["wire"]["tx"]["offered"], 1)
        self.assertEqual(result, replay([dict(rows[0], unexpected="ignored")]))

    def test_input(self):
        for rows in ([], [{}], [frame(0, t=1)], [frame(0, t=True)], [frame(0, "TX")],
                     [frame(0, length=13)], [frame(0, length=65550)], [frame(0, length=20.1)], [frame(False)],
                     [frame(0), frame(2)], [frame(0), frame(1, t=2), frame(2, t=1)],
                     [dict(frame(0), service="unrecognized")]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                replay(rows)
