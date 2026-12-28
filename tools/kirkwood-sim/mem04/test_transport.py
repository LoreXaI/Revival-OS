# SPDX-License-Identifier: GPL-3.0-or-later
import json
import unittest

from . import boundary, budget, transport
from .transfer import HERE


def data(name):
    return json.loads(
        (
            HERE.parents[2] / "wiki/docs/testing/evidence/mem04/v1" / (name + ".json")
        ).read_bytes()
    )


class Transport(unittest.TestCase):
    def test_three(self):
        v = data("transport")
        self.assertEqual(
            [x["clean"] for x in transport.report(v).values()], [36, 36, 20]
        )
        v["nonblock"]["rows"][1]["results"][0]["partial"] += 1
        self.assertRaises(ValueError, transport.report, v)

    def test_second(self):
        v = data("extra")
        d = boundary.report(v)
        self.assertEqual([len(x["rows"]) for x in d.values()], [148, 52, 36])
        ready = [r for r in d["boundary"]["rows"] if r["profile"].startswith("ready")]
        self.assertEqual(sum(r["aligned"] for r in ready), 2290)
        self.assertFalse(any(r["aligned_short"] for r in ready))
        self.assertEqual(sum(r["probes"] for r in ready), 0)
        v["boundary"]["rows"][1]["trace"]["short"][0][0] += 1
        self.assertRaises(ValueError, boundary.report, v)

    def test_step(self):
        v = data("budget")
        d = budget.report(v)
        self.assertEqual([x["correct"] for x in d.values()], [27, 19, 0])
        for r in d["step"]["rows"][1:19]:
            self.assertEqual(
                r["first"] == 65536, int(r["arm"]) > r["goal"] + 10 * r["mss"] + 2304
            )
        v["step"]["rows"][1]["results"][0]["target"] += 1
        self.assertRaises(ValueError, budget.report, v)


class Admission(unittest.TestCase):
    def test_map(self):
        from . import admission as m

        self.assertEqual(next(m.stairs(1448, 65160, 65536)), (46336, 48640, 48642))
        self.assertEqual(list(m.stairs(1448, 65160, 46336)), [])
        self.assertEqual(m.predict(1448, 65160, 65536, 48642), 65536)
        self.assertEqual(m.predict(1448, 65160, 65536, 48640), 46336)
        self.assertEqual(m.predict(1448, 65160, 65536, 48639), 46336)
        self.assertEqual(m.predict(1448, 47784, 65536, 44800), 60816)
        self.assertRaises(ValueError, m.predict, 1448, 1000, 65536, 44800)
        d = m.report(data("admission"))
        self.assertEqual([x["hits"] for x in d["comparisons"].values()], [60, 5])

    def test_credit(self):
        from . import flight

        q = flight.report(data("flight"))[1:]
        self.assertEqual(
            sum(
                r["advanced"] == 0 and r["pred"] == r["actual"] and r["stall"]
                for r in q
            ),
            10,
        )
        self.assertTrue(all(not r["retrans"] for r in q))
        self.assertEqual(
            sum(r["advanced"] > 0 and r["pred"] != r["actual"] for r in q), 5
        )

    def test_layout(self):
        from . import layout

        x = data("layout")
        self.assertEqual(layout.report(x)["tcp_truesize"], 768)
        x["section"] = "00"
        self.assertRaises(ValueError, layout.report, x)
