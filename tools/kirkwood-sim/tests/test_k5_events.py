# SPDX-License-Identifier: GPL-3.0-or-later
"""Integrated SIM-05 regressions. All durations are virtual ns."""
import unittest

from core.clock import Slice
from core.lab import Machine
from core.timed import Timed
from profiles.workloads import HORIZON, arrivals, shifted


def events(machine, action):
    return [e for e in machine.clock.trace if e["action"] == action]


class TimedEvents(unittest.TestCase):
    def test_irq_on_off_same_arrivals(self):
        # Both routes become visible at t=4000. A synthetic task has identical
        # CPU demand in both runs. Only its IRQ-off prefix changes.
        demand = [(1000, "sata", 0), (2000, "tx", 1)]
        for cpu_first in (False, True):
            for blocked, start in ((0, 4000), (6000, 6000)):
                m = Timed("c2", trace=True, cpu_first=cpu_first)
                m.clock.submit("cover", "task", lambda: Slice(8000, blocked, lambda: None))
                m.run(demand, 100000)
                self.assertEqual(m.status, "success")
                for name in ("line.9", "line.11"):
                    self.assertEqual([e["time_ns"] for e in events(m, name)], [4000])
                    self.assertEqual(events(m, name)[0]["before"]["irq_off"], bool(blocked))
                first = next(e for e in events(m, "dispatch") if "snapshot" in e["detail"])
                self.assertEqual((first["time_ns"], first["detail"]["snapshot"]), (start, (11, 9)))
                self.assertEqual((m.stats["irq_entries"], m.stats["tx_descriptors"],
                                  m.stats["sata_done"]), (1, 1, 1))
                self.assertEqual(m.clock.blocked, m.clock.totals["irq"] + blocked)
                self.assertEqual(m.clock.totals["task"], 8000)

    def test_edge_regression(self):
        demand = arrivals("edge", "light", 17)
        old = Machine("c2", profile="high").run(demand, HORIZON)
        new = Timed("c2", profile="high").run(demand, HORIZON)
        self.assertEqual((old.status, new.status), ("success", "success"))
        a, b = old.decisions[0], new.decisions[0]
        self.assertEqual((a["time_ns"], a["end_ns"], a["delta"]["tx"]), (263876, 415306, 0))
        self.assertEqual(next(t for t, k, _ in demand if k == "tx"), 327668)
        self.assertEqual(b["time_ns"], a["time_ns"])
        self.assertGreater(b["main_ns"][0], 327668)
        self.assertEqual((b["delta"]["tx"], b["delta"]["rx"], b["delta"]["refill"]), (63, 40, 40))
        self.assertLessEqual(b["request_ns"], b["write_ns"])
        self.assertLessEqual(b["write_ns"], b["end_ns"])
        self.assertEqual(new.stats["tx_descriptors"], old.stats["tx_descriptors"])

    def test_preemption_cost(self):
        for klass in (Machine, Timed):
            overlap, apart = [klass("c2").run(shifted(t), 100000) for t in (2000, 60000)]
            self.assertEqual((overlap.status, apart.status), ("success", "success"))
            self.assertEqual(overlap.clock.totals, apart.clock.totals)
            self.assertEqual(overlap.delays["app"][0] - apart.delays["app"][0], 6240)
            if klass == Timed:
                p = overlap.decisions[0]
                self.assertEqual(p["irq_ns"], 4640)
                self.assertEqual(p["cpu_ns"], 13610)
                self.assertEqual(p["end_ns"] - p["time_ns"], p["cpu_ns"] + p["irq_ns"])
                self.assertEqual(apart.decisions[0]["irq_ns"], 0)

    def test_main_boundary(self):
        # Entry 4900, base 1300, RX 870, refill 210+180. A TX not present
        # at MAIN is served only after rearming the MAC and a fresh IRQ.
        t = 7460
        for first in (False, True):
            for arrival in (t - 1, t, t + 1):
                m = Timed("c2", rx_usec=0, cpu_first=first).run(
                    [(0, "rx", 1), (arrival, "tx", 1)], 50000)
                self.assertEqual(m.status, "success")
                p = m.decisions[0]
                self.assertEqual(p["main_ns"][0], t)
                late = arrival > t or (arrival == t and first)
                self.assertEqual(p["delta"]["tx"], int(not late))
                self.assertEqual(m.stats["irq_eth"], 1 + int(late))
                self.assertEqual(m.stats["tx_descriptors"], 1)
                self.assertEqual(len(p["ext_ns"]), int(not late))

    def test_main_with_ext(self):
        m = Timed("c2", rx_usec=0).run([(0, "rx", 1), (7400, "ext", 0), (7461, "tx", 1)], 50000)
        self.assertEqual(m.status, "success")
        self.assertEqual(m.stats["irq_eth"], 1)
        self.assertEqual(m.decisions[0]["ext_ns"], [7830])
        self.assertEqual(m.decisions[0]["delta"]["tx"], 1)

    def test_posted_write(self):
        for fraction in (0, 50, 100):
            m = Timed("c2", rx_usec=0, mask_pct=fraction, mmio=1100, trace=True).run(
                [(0, "rx", 1), (8000, "tx", 1)], 50000)
            self.assertEqual(m.status, "success")
            p = m.decisions[0]
            write = 7830 + 220 * fraction // 100
            self.assertEqual((p["request_ns"], p["write_ns"], p["end_ns"]), (7830, write, 8050))
            self.assertEqual(events(m, "mask.visible")[0]["time_ns"], write + 1100)
            self.assertEqual(events(m, "line.11")[1]["time_ns"], write + 1100 + 2000)
        m = Timed("c2", rx_usec=0, mmio=1100).run([(0, "rx", 1)], 8500)
        self.assertTrue(m.orion.posted)
        self.assertEqual(m.status, "timeout")

    def test_persistent_line(self):
        for lag, empty in ((0, 0), (2300, 1)):
            m = Timed("c2", tail=lag).run([(0, "tx", 1)], 50000)
            self.assertEqual(m.status, "success")
            self.assertEqual((m.stats["irq_eth"], m.stats["irq_none"]), (1 + empty, empty))
            self.assertEqual((m.stats["polls"], m.stats["tx_descriptors"]), (1, 1))

    def test_coalescence(self):
        m = Timed("c2", tx_usec=10, trace=True).run(
            [(0, "tx", 1), (9999, "tx", 4), (10001, "tx", 1)], 100000)
        self.assertEqual(m.status, "success")
        self.assertEqual([e["time_ns"] for e in events(m, "tx.timer")], [10000, 20001])
        self.assertEqual([d["delta"]["tx"] for d in m.decisions], [5, 1])

    def test_oom_retry_and_cancellation(self):
        for supersede in (False, True):
            m = Timed("c2", rx_usec=0, trace=True)
            m.first_fault = {"fail_at": 1}
            demand = [(0, "rx", 1)] + ([(20000, "tx", 1)] if supersede else [])
            m.run(demand, 101000000)
            self.assertEqual(m.status, "success")
            self.assertEqual((m.stats["refill_attempts"], m.stats["refill_success"]), (2, 1))
            self.assertEqual(len(m.decisions), 2)
            deadline = m.decisions[0]["request_ns"] + 100000000
            self.assertEqual([e["time_ns"] for e in events(m, "retry")],
                             [] if supersede else [deadline])

    def test_admin_gap(self):
        m = Timed("r4").run([(0, "sata", 0), (20000, "smart", 0), (50000, "sata", 0)], 100000)
        self.assertEqual((m.status, m.stats["sata_done"], m.stats["admin_done"]), ("success", 2, 1))
        m = Timed("r4").run([(0, "sata", 0), (100, "smart", 0)], 100000)
        self.assertEqual(m.status, "precondition_failed")
        with self.assertRaises(ValueError):
            Timed("r4").run([(0, "smart", 2)], 100000)
