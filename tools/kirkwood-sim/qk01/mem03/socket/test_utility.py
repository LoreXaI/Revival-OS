# SPDX-License-Identifier: GPL-3.0-or-later
"""Functional tests. Synthetic stage timings are never exported."""
from copy import deepcopy
import unittest

from . import setup_plan as plan
from . import utility as u


def synthetic():
    net = u.read("qk01/mem-v1/net.json", plan.PIN)
    rows = []
    for i, step in enumerate(plan.schedule()["steps"], 1):
        variant, stage, _ = step["argv"]
        x = deepcopy(next(j for j in net["rows"] if j["variant"] == variant and j["stage"] == stage))
        x["start_ns"] = i * 10**10
        x["end_ns"] = x["start_ns"] + x["wall_ns"]
        if step["probe"] == "setup":
            repeat = x["accept"] - 2
            n = dict(start=1, finish=1, socket=2, bind=2, alg_set_key=2, close_parent=2,
                     accept4_first=2, accept4_repeat=repeat, close_child_first=2,
                     close_child_repeat=repeat, empty=256)
            stages = {k: dict(n=v, cpu_ns=v, wall_ns=2*v) for k, v in n.items()}
            stages["start"].update(cpu_ns=10, wall_ns=20)
            stages["finish"].update(cpu_ns=3, wall_ns=6)
            x.update(schema="mem02-s1-setup-v1", stages=stages,
                     empty_loop_cpu_ns=512, empty_loop_wall_ns=1024)
        rows.append(dict(id=step["id"], result=x))
    return rows


class Utility(unittest.TestCase):
    def test_sizes(self):
        for size in (0, 4096, 65536, 130992):
            self.assertEqual(u.lots(size), (0, 0))
        self.assertEqual(u.lots(130993), (2, 2))
        self.assertEqual(u.lots(245617), (3, 2))
        for size in (-1, 8*u.MIB + 1, True, 0.1):
            with self.assertRaises(ValueError):
                u.lots(size)

    def test_replay(self):
        x = u.calculate()
        a = x["get"]
        self.assertEqual((a["stock_calls"], a["message_calls"]), (3440, 1776))
        self.assertEqual(a["stock_calls"] - a["message_calls"], a["saved_calls"])
        self.assertEqual(a["session_parents_extra_ceiling_calls"], 48)
        self.assertEqual(x["five_gets_one_session"]["session_parents_extra_ceiling_calls"], 272)
        self.assertEqual(u.profile([4096, u.MIB])["session_parents_extra_ceiling_calls"], 0)

    def test_reduction(self):
        result = plan.summarize(synthetic())
        self.assertIsNone(result["performance_gain"])
        self.assertEqual(result["inclusive_stages"]["socket"]["n"], 14)
        self.assertEqual(result["metrics"]["cpu_ns"]["repeated_pair_total"], 1664)
        self.assertEqual(result["metrics"]["wall_ns"]["repeated_pair_total"], 3328)

    def test_rejection(self):
        rows = synthetic()
        for bad in (rows[1:], rows[::-1], rows[:3] + rows[2:3] + rows[4:]):
            with self.assertRaises(ValueError):
                plan.summarize(bad)
        for k, v in (("driver_ecb", "ecb-aes-aesni"), ("verified", False),
                     ("accept", 2), ("payload_mod64", 55), ("start_ns", 1)):
            bad = deepcopy(rows)
            bad[3]["result"][k] = v
            with self.assertRaises(ValueError):
                plan.summarize(bad)
