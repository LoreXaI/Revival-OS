# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent control points for the two-clock RAID1 model."""

import json
from unittest import TestCase

from .drbd import DOSE, UNIT, Controller, report, simulate


class DrbdTests(TestCase):
    def test_fifo_signed_and_restart(self):
        gate = Controller(4, 2048)
        self.assertEqual(gate.step(0, 0, 6553), (26212, 0, 6553, 6553, 6553))
        self.assertEqual(gate.step(0, 3968, 6553), (2048, 19659, -5394, 1159, 1159))
        # Outstanding corrections survive a sample with no measured activity.
        self.assertEqual(gate.step(0, 0, 6553)[:2], (26212, -3076))

    def test_one_slot(self):
        self.assertEqual(simulate(steps=1), simulate(steps=1, planned=False))

    def test_frozen_predictions(self):
        slow = simulate(paced=False)["summary"]
        fast = simulate()["summary"]
        self.assertGreater(fast["MiB_s"], 19.375)
        self.assertGreater(fast["activations"], slow["activations"])
        self.assertLess(fast["issue10_KiB"], slow["issue10_KiB"])
        self.assertEqual(slow["issue10_KiB"], 31 * 64)

    def test_no_double_count(self):
        data = simulate(stall=(1000000, 1500000))
        for t, completed, flight, a, b, *_ in data["feedback"]:
            trace = data["events"]
            self.assertEqual(
                completed, UNIT * sum(t - 100000 < end <= t for _, end, _ in trace)
            )
            self.assertEqual(flight, UNIT * sum(s < t < end for s, end, _ in trace))
            self.assertEqual(flight, max(a, b))
            if 1000000 < t <= 1500000:
                self.assertEqual([completed, a, b], [0, 0, 3968])
        self.assertEqual(data["summary"]["logical_sectors"], DOSE)
        self.assertEqual(data["summary"]["per_member_sectors"], [DOSE] * 2)

    def test_gates_and_grants(self):
        r = report()
        self.assertEqual(r, json.loads(json.dumps(r)))
        self.assertEqual(len(r["rows"]), 80)
        for row in r["rows"]:
            s = dict(zip(r["columns"], row, strict=True))
            self.assertEqual(
                s["offered_sectors"], DOSE + s["expired_sectors"] + s["remaining_grant"]
            )
            self.assertEqual(s["activations"], s["empty"] + s["useful"])
            self.assertLessEqual(
                s["high_sectors"][2], UNIT * (128 if s["load"] == "deep" else 31)
            )
            self.assertLessEqual(s["offered_sectors"], s["feedback_samples"] * 6553)
        for mode, rows in r["samples"].items():
            self.assertTrue(all(0 <= row[-1] <= 6553 for row in rows), mode)

    def test_bad_input(self):
        for bad in (
            {"depth": 0},
            {"cap": 0},
            {"steps": 0},
            {"stall": (1, 1)},
            {"mode": "unknown"},
        ):
            with self.assertRaises(ValueError):
                simulate(**bad)
