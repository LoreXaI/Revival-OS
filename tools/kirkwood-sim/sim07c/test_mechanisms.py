# SPDX-License-Identifier: GPL-3.0-or-later
import unittest

from . import ackclock, arithmetic, census, joint, pressure, timers
from .__main__ import read


class Mechanisms(unittest.TestCase):
    def test_expiry(self):
        data = read("timers.json")
        r = timers.report(data)
        self.assertEqual(
            (r["events"], r["firings"], r["total_copies"]), (33447, 64, 45)
        )
        e = [e for row in r["rows"] for e in row["episodes"] if e["branch"] == "R"]
        self.assertEqual(sum(r["credit_B"] == 0 and r["queued_B"] > 0 for r in e), 27)
        self.assertEqual(sum(r["credit_B"] > 0 and r["queued_B"] == 0 for r in e), 18)
        f = next(e for c in data["cases"] for e in c["events"] if e[1] == "F")
        f[4] += 1
        with self.assertRaisesRegex(ValueError, "expiry"):
            timers.report(data)
        f[4] -= 1
        f[0] += 1
        with self.assertRaisesRegex(ValueError, "gap"):
            timers.report(data)

    def test_counter_equivalence(self):
        data = read("joint.json")
        r = joint.report(data)
        self.assertEqual([x["match"] for x in r.values()], [0, 14, 2])
        regular, irregular = r["joint-g9c"]["rows"][2:]
        self.assertEqual(regular["groups"], {15: 35})
        self.assertEqual(irregular["groups"], {7: 17, 15: 1, 23: 17})
        self.assertTrue(all(x["match_with_totals"] for x in (regular, irregular)))
        data["joint-g9c"]["cases"][2]["data_in"] -= 1
        with self.assertRaisesRegex(ValueError, "delivery"):
            joint.report(data)

    def test_controls(self):
        r = arithmetic.report(pressure.report(read("pressure.json")))
        self.assertEqual((r["bilateral"], r["hits"]), (34, 1))
        self.assertFalse(any(x["identity"] for x in r["pressure"]))
        self.assertEqual(r["positive_by_divisor"]["sockets"]["15"], 3)
        gauges = census.report(read("census.json"))
        self.assertEqual([r[2] for r in gauges["b2"]], [10, 10, 266, 10])
        self.assertTrue(all(r[4:9] == [None, 0, 0, None, None] for r in gauges["b2"]))
        self.assertEqual(sum(gauges["hist"][i] for i in [30, 31, 32, 33, 45]), 0)

    def test_acks(self):
        d, w = read("gro.json"), read("windows.json")
        r = ackclock.observed(d, w)
        self.assertEqual(
            sum(r[k]["16"]["same_span"] for k in ("1-24", "25-49 except 47", "47")),
            1436,
        )
        w["capture"] = "foreign"
        with self.assertRaises(ValueError):
            ackclock.observed(d, w)

    def test_receive_path(self):
        base = ackclock.simulate()
        self.assertEqual(base["groups"], {1: 1, 16: 28, 15: 18, 5: 1})
        self.assertEqual(ackclock.simulate(refill=1)["groups"], base["groups"])
        self.assertEqual(ackclock.simulate(ring=8)["first_drop"], 10)
        reverse = ackclock.simulate(period=0, reverse=192000)
        self.assertEqual(
            (
                reverse["ack_out_peak20"],
                reverse["ack_in_peak20"],
                reverse["largest_release"],
            ),
            (2, 16, 1),
        )
        self.assertEqual(base["largest_release"], 16)
        self.assertLessEqual(ackclock.simulate(credit=8)["largest_release"], 8)
