"""Run from qk01 with python3 -B -m unittest bridge.test_bridge."""
from copy import deepcopy
import unittest

import bridge


def seal(packet):
    packet["digest"] = bridge.fingerprint(packet)
    return packet


class Contract(unittest.TestCase):
    def setUp(self):
        self.p = bridge.fixture()

    def test_functional_only(self):
        self.p["scenario"]["storage"]["probe"] = False
        guest = self.p["guest"]
        guest["events"] = []
        guest["storage"]["counts"] = {}
        packet = bridge.pack(self.p["scenario"], self.p["run"], guest)
        self.assertIsNone(bridge.replay(packet)["storage"])
        self.assertEqual(packet["quality"]["storage_mode"], "aggregates_only")

    def test_same_tick_and_fua(self):
        for row in self.p["guest"]["events"]:
            row.update(submit=1, complete=1, fua=row["op"] == "write")
        base = bridge.replay(seal(self.p))
        self.assertEqual(base["storage"]["fua"], 2)
        self.assertEqual(base["storage"]["flushes"], 2)
        self.assertEqual(base["storage"]["completed"], 6)
        self.assertEqual(base["storage"]["irq"], 2)
        z = bridge.replay(self.p, {k:0 for k in base["costs"]})
        self.assertEqual(z["storage"]["finish_ns"], 0)
        self.assertEqual(z["storage"]["cpu_ns"], 0)
        self.assertEqual(z["functional"], base["functional"])

    def test_compare(self):
        with self.assertRaises(ValueError):
            bridge.compare(self.p, self.p)
        other = deepcopy(self.p)
        other["run"].update(id="synthetic.2", replica=2)
        self.assertTrue(bridge.compare(self.p, seal(other))["equal_invariants"])
        other["scenario"]["seed"] += 1
        with self.assertRaises(ValueError):
            bridge.compare(self.p, seal(other))

    def test_counterfactual(self):
        a = bridge.replay(self.p)
        b = bridge.replay(self.p, {"read_mmio": a["costs"]["read_mmio"] + 200})
        self.assertGreater(b["storage"]["cpu_ns"], a["storage"]["cpu_ns"])
        self.assertEqual(b["functional"], a["functional"])
        for invalid in [{"irq_entry":1.1},{"sector_ns":False},{"read_mmio":-1},{"replicate":True}]:
            with self.assertRaises(ValueError):
                bridge.replay(self.p, invalid)

    def test_incomplete(self):
        with self.assertRaises(ValueError):
            bridge.pack({}, {}, {})
        for mutate in [
            lambda p: p["guest"].update(unchecked_events=[]),
            lambda p: p["guest"]["storage"]["stats"].update(after={}),
            lambda p: p["guest"]["services"].append(deepcopy(p["guest"]["services"][0])),
            lambda p: p["guest"]["services"][0].update(read_B=1),
            lambda p: p["guest"]["services"][1].update(sha256="0"*64),
            lambda p: p["guest"]["storage"]["check"].update(position=0),
            lambda p: p["guest"]["storage"]["counts"].update(sdc=4),
            lambda p: p["guest"]["storage"].update(geometry="raid0"),
            lambda p: p["guest"]["events"][1].update(owner="md_logical"),
            lambda p: p["clock"]["host"].update(tick_ns=1000),
            lambda p: p["run"].update(reserve="holdout"),
            lambda p: p["quality"].update(calibrated=True)
        ]:
            candidate = deepcopy(self.p)
            mutate(candidate)
            with self.assertRaises(ValueError):
                bridge.validate(seal(candidate))
