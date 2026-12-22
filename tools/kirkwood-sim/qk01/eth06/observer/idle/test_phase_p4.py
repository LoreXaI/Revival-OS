# SPDX-License-Identifier: GPL-3.0-or-later
from pathlib import Path
import json
from unittest import TestCase

from . import phase, p4

ROOT = Path(__file__).resolve().parents[6]/"wiki/docs/testing/evidence/eth06"


def load(name):
    return json.loads((ROOT/"idle-phase-v1"/name).read_bytes())


class Scenarios(TestCase):
    def test_p4(self):
        data = load("p4-input.json")
        self.assertEqual(p4.predict(data), load("p4-forecast.json"))
        for field in ("zero_block_io_wakes_and_smart_attempts","zero_nfs_rpc_and_procedures"):
            bad = load("p4-input.json")
            bad["p012"][1][field] = False
            with self.assertRaises(ValueError):
                p4.predict(bad)
        data["profile"]["replicas"][0] = p4.P3
        with self.assertRaises(ValueError):
            p4.predict(data)

    def test_conservation(self):
        traces = json.loads((ROOT/"idle-v1/traces.json").read_bytes())["cases"]
        series = load("seconds.json")
        for name, row in series.items():
            phase.check(row, traces[name])
            self.assertEqual(phase.describe(row), load("windows.json")["cases"][name])
        calls = [r for r in series["auto-full"]["health"] if r["origin"] == "storage"]
        self.assertEqual(len(calls), 9)
        self.assertEqual([sum(c[k] for c in calls) for k in ("tasks","execs","with_exec")],
                         [1003,390,374])

    def test_endpoints(self):
        bins = [1]*300
        self.assertEqual(phase.windows(bins,0),[15]*20)
        self.assertEqual(phase.windows(bins,1),[15]*18)
        self.assertEqual(phase.windows(bins,29),[15]*18)
