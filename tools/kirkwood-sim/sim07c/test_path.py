# SPDX-License-Identifier: GPL-3.0-or-later
import json
import unittest
from pathlib import Path

from . import bridge, history, path, physical

ROOT = Path(__file__).resolve().parents[3] / "wiki/docs/testing/evidence/sim07c/v1"


class PathTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = path.report()
        cls.c = cls.result["cases"]

    def test_negotiation(self):
        for a in range(4):
            for b in range(4):
                self.assertEqual(path.resolve(a, b), path.resolve(b, a)[::-1])
        self.assertEqual(path.resolve(1, 1), (True, True))
        self.assertEqual(path.resolve(3, 2), (True, False))
        self.assertEqual(path.resolve(1, 2), (False, False))

    def test_traffic(self):
        for r in self.c.values():
            c = r["counts"]
            self.assertEqual(c["tcp"] + c["copies"], 736)
            self.assertEqual(r["R"], c["foreign"] + c["ring_data"] + c["stack_data"])
        self.assertEqual(self.c["same"]["R"], self.c["phase"]["R"])
        self.assertEqual(self.c["solo"]["counts"]["port_peak"], 1)
        self.assertEqual(self.c["direct"]["counts"]["port_peak"], 0)
        self.assertGreater(self.c["same"]["counts"]["port_data"], 0)
        self.assertTrue(
            all(
                not self.c[k]["counts"]["copies"]
                for k in ("split", "phase", "solo", "reader_only")
            )
        )
        self.assertGreater(self.c["slow_output"]["counts"]["port_data"], 0)
        self.assertEqual(self.c["slow_output"]["R"], 0)
        self.assertEqual(self.c["other_ingress"]["counts"]["other_nic"], 640)
        self.assertGreater(self.c["post_NIC"]["R"], 0)
        self.assertEqual(len(self.result["sweep"]), 60)
        self.assertFalse(any(row[3] for row in self.result["sweep"] if row[2] == 60))

    def test_pause(self):
        for k in ("slow_rx", "disabled_mac", "opposite"):
            self.assertGreater(self.c[k]["counts"]["ring_data"], 0)
        self.assertEqual(self.c["disabled_mac"]["down"]["honored"], 0)
        self.assertGreater(self.c["disabled_mac"]["down"]["sent"], 0)
        self.assertEqual(self.c["shift_loss"]["up"]["sent"], 0)
        self.assertGreater(self.c["shift_loss"]["counts"]["port_data"], 0)
        self.assertEqual(self.c["both"]["counts"]["copies"], 0)
        self.assertEqual(self.c["both"]["counts"], self.c["asymmetric"]["counts"])
        self.assertGreater(self.c["both"]["common"]["later"], 0)
        self.assertTrue(
            all(b - a == 8 for a, b in self.c["both"]["down"]["stop_resume_slots"])
        )

    def test_physical_windows(self):
        w = json.loads((ROOT / "windows.json").read_bytes())
        a = physical.report(w)
        self.assertEqual(a["full_credit"], 48)
        self.assertEqual(a["reads"][46]["min_margin"], 1600376)
        self.assertEqual(a["reads"][46]["sacks"], 13)
        self.assertEqual(a["reads"][46]["min_right_pure"], 2670808)
        w["reads"][46]["acks"][0][2] = 0
        self.assertEqual(physical.report(w)["full_credit"], 47)

    def test_history(self):
        h = history.report(json.loads((ROOT / "mac.json").read_bytes()))
        self.assertEqual(sum(r["S"] for r in h["ram"]), 446)
        self.assertTrue(
            all((r["max_R"] > 500) == (r["R_minus_S"] > 500) for r in h["ram"])
        )
        self.assertFalse(any(r[k] for r in h["flow_control"] for k in history.FC))
        self.assertEqual([len(x) for x in h["B2_accounting"]], [1, 2, 7, 35])


class GuestTest(unittest.TestCase):
    def setUp(self):
        self.w = json.loads((ROOT / "bridge.json").read_bytes())

    def test_gaps(self):
        g = bridge.report(self.w["G"])
        self.assertEqual(len(g["cases"]), 18)
        self.assertEqual(g["scores"]["dt_jump"]["tp"], 6)
        self.assertEqual(g["scores"]["dt_max"]["fn"], 2)
        for x in g["cases"]:
            self.assertFalse(any(map(any, x["errors"])))
            kind = x["case"]["scenario"]
            if kind == "late":
                self.assertGreater(x["gap"]["original_ns"], x["gap"]["fill_ns"])
            elif kind == "hold":
                self.assertLess(x["ack_in_ns"], x["first_copy_ns"])
                self.assertLess(x["first_copy_ns"], x["ack_out_ns"])
                self.assertEqual(x["repeated_B"], 376)
            elif kind == "shared":
                self.assertEqual(x["drops_by_offset"], [0, 9, 0])
            elif kind == "short":
                self.assertFalse(x["gap"]["copy"])

    def test_priority(self):
        g = bridge.report(self.w["G3"])
        self.assertEqual(len(g["cases"]), 24)
        self.assertEqual(
            sum(x["drops"] != x.get("predicted_drops", 0) for x in g["cases"]), 6
        )
        for x in g["cases"]:
            if x["case"].get("overtake") == 8:
                self.assertFalse(x["gap"]["copy"])
                self.assertEqual((x["retr"], x["dsack"]), (1, 1))

    def test_incomplete(self):
        c = self.w["G"]["cases"][0]
        del c["rows"][next(i for i, row in enumerate(c["rows"]) if row[5])]
        with self.assertRaises(ValueError):
            bridge.episode(c)
