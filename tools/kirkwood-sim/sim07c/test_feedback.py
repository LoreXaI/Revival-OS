# SPDX-License-Identifier: GPL-3.0-or-later
import json
import unittest

from .feedback import HORIZON, MSS, STEP, WRITE, Fifo, report, simulate, summarize


class FeedbackTest(unittest.TestCase):
    def test_fifo(self):
        q = Fifo()
        self.assertEqual(q.serve([(4, False), (8, True)], 0), [])
        self.assertEqual(q.serve([(2, False)], 7), [(4, False), (3, True)])
        self.assertEqual(q.pending, 7)
        self.assertEqual(q.serve([], 8), [(5, True), (2, False)])
        self.assertEqual(q.pending, 0)

    def test_accounting(self):
        d = report()
        json.dumps(d, allow_nan=False)
        self.assertFalse(d["fit_allowed"])
        self.assertEqual(len(d["rows"]), 72)
        self.assertEqual(
            [d["prior_trim"][k] for k in ("phases", "impossible", "improvements")],
            [448, 320, 0],
        )
        for r in d["rows"]:
            trace = simulate(
                r["stage"],
                r["read_MiB"],
                r["load"],
                r["price"],
                damp=r["damp"],
                pulse=r["pulse"],
                selective=r["selective"],
            )
            cpu = 0
            copies = 0
            for t in trace:
                self.assertLessEqual(t["cpu_busy"], STEP + 1e-8)
                self.assertLessEqual(t["admitted"], t["offered"])
                self.assertLessEqual(t["tcp"], t["admitted"] + 1e-6)
                self.assertLessEqual(t["smb"], t["prepared"] + 1e-6)
                self.assertLessEqual(t["prepared"], t["offered"] + 1e-6)
                cpu += t["cpu_demand"] - t["cpu_busy"]
                self.assertAlmostEqual(cpu, t["cpu"], places=6)
                self.assertLessEqual(t["duplicate"], copies + 1e-6)
                copies += t["repeat"] * MSS
            for k in ("offered", "admitted", "tcp", "smb", "prepared"):
                self.assertAlmostEqual(t[k], HORIZON * WRITE, places=6)
            self.assertAlmostEqual(t["duplicate"], copies, places=6)
            self.assertEqual(t["middle"] + t["receiver"] + t["cpu"], 0)
            if not r["pulse"] or not r["selective"]:
                self.assertEqual(r["events"], 0)
            if not r["pulse"]:
                self.assertEqual(r["drain_steps"], 0)
                self.assertEqual(r["combined_MiB_s"], 8)

    def test_cost_and_damping(self):
        def run(price, load, damp=False):
            return summarize(simulate("cpu", 1, load, price, damp=damp), 1)

        self.assertEqual([run(p, 0.99)["events"] for p in (0, 1, 4)], [28, 29, 37])
        self.assertEqual(
            [run(p, 0.999)["late_drift_us_step"] for p in (0, 1, 4)],
            [-15.625, -5.415, 25.215],
        )
        ref, slow = run(4, 0.999), run(4, 0.999, True)
        self.assertLess(slow["events"], ref["events"])
        self.assertLess(slow["after_drain_MiB_s"], ref["after_drain_MiB_s"])
        self.assertGreater(slow["background_us"], ref["background_us"])

    def test_location(self):
        a, b = (simulate(s, 1, 0.999, 4) for s in ("middle", "receiver"))
        self.assertEqual([r["tcp"] for r in a], [r["tcp"] for r in b])
        self.assertGreater(max(r["middle"] for r in a), 0)
        self.assertGreater(max(r["receiver"] for r in b), 0)
        self.assertEqual(max(r["middle"] for r in b), 0)
        self.assertEqual(sum(r["repeat"] for r in a), 10)
        self.assertEqual(max(r["receiver"] for r in a), 0)

    def test_granularity(self):
        pairs = {}
        for r in report()["rows"]:
            k = tuple(
                r[x] for x in ("stage", "price", "load", "pulse", "damp", "selective")
            )
            pairs.setdefault(k, {})[r["read_MiB"]] = r
        self.assertEqual(len(pairs), 36)
        for group in pairs.values():
            a, b = group[1], group[8]
            self.assertEqual(a["prepared_MiB"], b["prepared_MiB"])
            self.assertEqual([x["native"]["pauses_ge500ms"] for x in (a, b)], [0, 2])
            self.assertLess(a["native"]["first_us"], b["native"]["first_us"])
            self.assertEqual(
                a["delivered_MiB"]["last_us"], b["delivered_MiB"]["last_us"]
            )

    def test_off_grid(self):
        with self.assertRaises(ValueError):
            simulate("cpu", 2, 0.999, 4)
