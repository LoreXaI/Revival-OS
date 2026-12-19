# SPDX-License-Identifier: GPL-3.0-or-later
"""Inject events *inside* the callback, separate from the point-in-time C tests."""
import unittest

from adapters.timed_reference import isolated, verify
from devices.mac import Mac
from devices.timed_mac import poll_steps


def scheduled(stage="c2", **arrival):
    mac = Mac(stage)
    mac.arrive(**arrival)
    if not mac.irq():
        raise ValueError("unscheduled")
    return mac


def run(mac, budget=64, inject=None, **errors):
    history = []
    steps = poll_steps(mac, budget, **errors)
    while True:
        try:
            item = next(steps)
        except StopIteration as stop:
            return stop.value, history
        history.append(item[0])
        if inject:
            inject(item, mac)


class TimedMac(unittest.TestCase):
    def test_control(self):
        self.assertEqual(verify(), 22267)

    def test_faults_and_zero_budget(self):
        for stage in ("r4", "c1", "c2", "c3"):
            for kind in ("fail_at", "map_error_at"):
                mac = scheduled(stage, rx=45)
                d = isolated(mac, 64, **{kind: 18})
                self.assertEqual((d["attempts"], d["refill"], mac.holes), (18, 17, 28))
                self.assertTrue(mac.timer)
                self.assertTrue(mac.retry())
                self.assertEqual(isolated(mac, 64)["refill"], 28)
                self.assertEqual(mac.holes, 0)
            mac = scheduled(stage, tx=1)
            d, ops = run(mac, 0)
            self.assertEqual((mac.tx, d["returned"], d["complete"], ops),
                             (1, 0, 0, ["poll_base", "exit"]))
            self.assertTrue(mac.masked and mac.scheduled)

    def test_edge(self):
        # 40 RX and a masked arrival before the last collect.
        for stage, tx, ref, rearm in (("r4", 0, 24, 0), ("c1", 0, 24, 0), ("c2", 63, 40, 1)):
            def arrive(op, m):
                if op[0] == "rx_frame" and not m.tx:
                    m.arrive(tx=63)
                    self.assertFalse(m.line)
                    self.assertFalse(m.work_tx)
            mac = scheduled(stage, rx=40)
            d, ops = run(mac, inject=arrive)
            self.assertEqual((d["tx"], d["refill"], d["rearm"]), (tx, ref, rearm))
            if stage == "c2":
                self.assertLess(ops.index("read_main"), ops.index("read_ext"))
                self.assertLess(ops.index("update_work"), ops.index("tx_lock"))
            else:
                self.assertNotIn("read_main", ops)
                self.assertTrue(mac.raw_tx)
                self.assertEqual(run(mac)[0]["tx"], 48 if stage == "r4" else 63)

    def test_tx_after_main(self):
        # A summary that was clear at MAIN cannot be reconsidered without
        # another collect. This remains true if TX arrives before rearm.
        for boundary in ("read_main", "collect", "complete_request",
                         "complete_accept", "rearm", "write_mask", "exit"):
            def arrive(op, m):
                if op[0] == boundary:
                    m.arrive(tx=5)
                    self.assertEqual(m.line, boundary in ("write_mask", "exit"))
            mac = scheduled(rx=1)
            d, ops = run(mac, inject=arrive)
            self.assertEqual((d["tx"], d["complete"], d["completed"], d["rearm"]),
                             (0, 1, 1, 1))
            self.assertTrue(mac.line)
            self.assertNotIn("read_ext", ops)
            self.assertTrue(mac.irq())
            self.assertEqual(run(mac)[0]["tx"], 5)

    def test_ext_gated_by_main(self):
        # MAIN contained an empty EXT summary. Late TX can be observed
        # at EXT, but later RX needs a subsequent MAIN.
        mac = scheduled(tx=1)
        mac.arrive(ext=True)
        snapshots = []

        def arrive(op, m):
            if op[0] == "read_main" and not snapshots:
                m.arrive(tx=5, rx=2)
            if op[0] == "update_work":
                snapshots.append((m.work_tx, m.work_rx, m.raw_rx))
        d, ops = run(mac, inject=arrive)
        self.assertEqual(snapshots, [(True, False, True), (False, True, False)])
        self.assertEqual((ops.count("read_ext"), d["rx_ack"], d["tx"], d["rx"]), (1, 1, 6, 2))

    def test_late_rx_during_repoll(self):
        for stage in ("r4", "c1", "c2"):
            mac = scheduled(stage, tx=65)
            mac.arrive(rx=1)
            for i in range(33):
                d, ops = run(mac)
                self.assertEqual((d["tx"], d["rx_ack"], d["returned"]), (64, 0, 64))
                self.assertNotIn("read_main", ops)
                if i < 32:
                    mac.arrive(tx=64)
            d, _ = run(mac)
            self.assertEqual((d["tx"], d["rx_ack"], d["rx"]), (1, 1, 1))

    def test_post_complete_interrupt(self):
        def irq(op, m):
            if op[0] == "write_mask":
                m.arrive(tx=8)
                self.assertTrue(m.irq())
        mac = scheduled(rx=1)
        d, _ = run(mac, inject=irq)
        self.assertEqual((d["completed"], mac.masked, mac.scheduled), (1, True, True))
        self.assertEqual(run(mac)[0]["tx"], 8)

    def test_missed_and_stalled(self):
        def missed(op, m):
            if op[0] == "complete_request":
                m._schedule()
        mac = scheduled(tx=1)
        d, ops = run(mac, inject=missed)
        self.assertEqual((d["complete"], d["completed"], d["rearm"]), (1, 0, 1))
        self.assertEqual(ops[-4:], ["complete_missed", "rearm", "write_mask", "exit"])
        self.assertTrue(mac.scheduled)
        mac = scheduled(ext=True, persistent=True)
        d, ops = run(mac)
        self.assertTrue(mac.stalled)
        self.assertEqual(d["stalled"], 1)
        self.assertNotIn("exit", ops)
        self.assertNotIn("write_mask", ops)

    def test_new_cause_supersedes_stall(self):
        mac = scheduled(ext=True, persistent=True)
        sent = False

        def inject(op, m):
            nonlocal sent
            if op[0] == "read_ext" and not sent:
                sent = True
                m.arrive(tx=1)
        d, ops = run(mac, inject=inject)
        self.assertEqual((d["tx"], d["stalled"], ops.count("read_ext")), (1, 1, 3))
        self.assertNotIn("write_mask", ops)

    def test_phase_boundaries(self):
        mac = scheduled(rx=2, tx=4)
        readings = []

        def snapshot(op, m):
            readings.append((op, m.tx, m.rx, m.holes))
        d, _ = run(mac, inject=snapshot)
        self.assertEqual(d["refill"], 2)
        self.assertIn((("tx_desc", 4), 4, 2, 0), readings)
        self.assertIn((("rx_frame", 2), 0, 2, 0), readings)
        self.assertIn((("refill_publish", 2), 0, 0, 2), readings)
        self.assertIn((("read_main", 0), 0, 0, 0), readings)
