# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic PC fixtures. Role zero deliberately occupies port two."""
import copy
import json
import unittest

import led


def fixture():
    state = dict(edge="start", run="a"*64, boot="b"*64, build="c"*64, raid="d"*64,
                 generation=10, uptime_cs=[10000, 10001], reads_cs=[],
                 checks=dict.fromkeys(led.CHECKS, True),
                 members=[dict(port_no=p, ata="ata"+str(2+p), diskseq=7+p,
                               bdf="0000:01:00.0", pci_id="11ab:7042",
                               identity=str(p)*64, probe_cs=9990, power="spinning")
                          for p in (2, 1)],
                 stat={k: dict.fromkeys(led.FIELDS+("in_flight",), 0)
                       for k in led.DEVICES})
    yield copy.deepcopy(state)
    for i, p in enumerate((0, 1, 0, 2, 0, 2, 0), 1):
        start = state["uptime_cs"][1]
        end = start + (80 if p else 400 if i == 3 else 200)
        state.update(edge=str(i), uptime_cs=[end, end+1], green=p,
                     reads_cs=list(range(start+5, start+80, 10)) if p else [],
                     direct_ro=bool(p))
        if p:
            for dev in ("part", "whole"):
                row = state["stat"][dev+str(2-p)]
                row["reads"] += 8
                row["read_sectors"] += 64
        yield copy.deepcopy(state)


class Review(unittest.TestCase):
    def test_reversed_roles(self):
        rows = list(fixture())
        report = led.review(iter(rows))
        self.assertTrue(report["nominal_order"])
        self.assertEqual(report["identities"], {"1": "1"*64, "2": "2"*64})
        self.assertEqual(report["pulses_cs"], [[rows[i]["reads_cs"][0],
                                                rows[i]["reads_cs"][-1]] for i in (2, 4, 6)])

    def test_inverted_wiring(self):
        rows = list(fixture())
        for s in rows[1:]:
            if s["green"]:
                s["green"] = 3 - s["green"]
        self.assertEqual(led.review(iter(rows))["port_to_green"], {1: 2, 2: 1})

    def test_observe_any_position(self):
        rows = list(fixture())
        for s in rows[1:]:
            if s["green"]:
                s["green"] += 2
        report = led.review(iter(rows))
        self.assertEqual(report["port_to_green"], {1: 3, 2: 4})
        self.assertFalse(report["nominal_order"])

    def test_interruptions(self):
        for key in led.CHECKS:
            rows = list(fixture())
            rows[-1]["checks"][key] = False
            with self.assertRaises(ValueError):
                led.review(iter(rows))
        for key, value in (("diskseq", 18), ("power", "unknown"), ("power", "standby"),
                           ("probe_cs", 0), ("identity", "f"*64), ("port_no", 1),
                           ("pci_id", "other"), ("ata", "ata9")):
            rows = list(fixture())
            rows[1]["members"][0][key] = value
            with self.assertRaises(ValueError):
                led.review(iter(rows))

    def test_counters(self):
        for key in led.DEVICES:
            for field in led.FIELDS + ("in_flight",):
                rows = list(fixture())
                rows[2]["stat"][key][field] += 1
                with self.assertRaises(ValueError):
                    led.review(iter(rows))

    def test_sequence(self):
        for edge, key, value in ((1, "green", 1), (2, "green", None), (6, "green", 1),
                                 (4, "direct_ro", False), (6, "reads_cs", []),
                                 (7, "generation", 9), (4, "raid", "e"*64),
                                 (3, "uptime_cs", [10, 11])):
            rows = list(fixture())
            rows[edge][key] = value
            with self.assertRaises(ValueError):
                led.review(iter(rows))
        with self.assertRaises(StopIteration):
            led.review(iter(list(fixture())[:-1]))
        with self.assertRaises(ValueError):
            led.review(iter(list(fixture()) * 2))


if __name__ == "__main__":
    for row in fixture():
        print(json.dumps(row))
