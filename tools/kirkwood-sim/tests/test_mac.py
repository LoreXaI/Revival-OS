# SPDX-License-Identifier: GPL-3.0-or-later
import unittest

from adapters.eth_reference import raw_wait, verify
from devices.mac import Mac


class MacTests(unittest.TestCase):
    def test_compiled_c_fingerprints(self):
        verify()

    def test_initial_debt(self):
        for stage, expected in (("c2", [64] * 8), ("c3", [48, 32, 16, 0, 0, 0, 0, 0])):
            mac = Mac(stage, holes=64)
            for i, debt in enumerate(expected):
                mac.arrive(rx=64)
                if i == 0:
                    self.assertTrue(mac.irq())
                before = mac.holes
                sample = mac.poll()
                self.assertEqual((sample["rx"], sample["refill"]), (64, 64 + before - debt))
                self.assertEqual(mac.holes, debt)

    def test_continuous_tx(self):
        for stage in ("r4", "c1", "c2", "c3"):
            self.assertEqual(raw_wait(stage, 32, 10_000),
                             dict(first_ack=None, waited_polls=32, wait_ns=320_000, censored=True))
            self.assertEqual(raw_wait(stage, 34, 10_000),
                             dict(first_ack=34, waited_polls=33, wait_ns=330_000, censored=False))

    def test_ext_and_stale_delivery(self):
        mac = Mac("r4")
        self.assertFalse(mac.irq())
        mac.arrive(ext=True)
        self.assertTrue(mac.line)
        self.assertTrue(mac.irq())
        self.assertFalse(mac.line)
        self.assertEqual((mac.irq_entries, mac.irq_handled, mac.empty_ext), (2, 1, 1))
        self.assertTrue(mac.scheduled)
        out = mac.poll()
        self.assertEqual((out["returned"], out["completed"], out["rearm"]), (0, 1, 1))
        mac.arrive(ext=True, persistent=True)
        self.assertTrue(mac.irq())
        out = mac.poll()
        self.assertEqual((out["stalled"], out["completed"], out["rearm"]), (1, 0, 0))
        self.assertTrue(mac.ext)
        with self.assertRaises(RuntimeError):
            mac.poll()

    def test_failure_retains_the_slot_and_retry_is_finite(self):
        for stage in ("r4", "c1", "c2", "c3"):
            for name in ("fail_at", "map_error_at"):
                mac = Mac(stage)
                mac.arrive(rx=5)
                mac.irq()
                out = mac.poll(**{name: 3})
                self.assertEqual(out["alloc_errors"], int(name == "fail_at"))
                self.assertEqual(out["map_errors"], int(name == "map_error_at"))
                self.assertEqual((out["attempts"], out["refill"], mac.holes), (3, 2, 3))
                for _ in range(3):
                    self.assertFalse(mac.scheduled)
                    self.assertTrue(mac.retry())
                    self.assertFalse(mac.retry())
                    self.assertEqual(mac.poll(**{name: 1})["attempts"], 1)
                    self.assertEqual(mac.holes, 3)
                # Five descriptors consumed, only two returned to DMA.
                mac.arrive(rx=128)
                self.assertEqual((mac.rx, mac.rx_drops), (125, 3))
                mac.irq()
                for _ in range(6):
                    mac.poll()
                    if not mac.scheduled:
                        break
                self.assertFalse(mac.scheduled or mac.timer or any(mac.pending().values()))

    def test_zero_budget_and_missed(self):
        mac = Mac("c2")
        mac.arrive(rx=1)
        mac.irq()
        mac.poll(fail_at=1)
        self.assertTrue(mac.timer)
        mac.arrive(tx=1)
        mac.irq()
        self.assertEqual(mac.poll(0)["attempts"], 0)
        self.assertFalse(mac.timer or mac.oom)
        self.assertTrue(mac.scheduled)
        self.assertEqual(mac.poll()["refill"], 1)
        mac.arrive(rx=1)
        mac.irq()
        mac.poll(fail_at=1)
        self.assertTrue(mac.retry())
        mac.arrive(tx=1)
        mac.irq()
        out = mac.poll()
        self.assertEqual((out["complete"], out["completed"], out["rearm"]), (1, 0, 1))
        self.assertTrue(mac.scheduled)
        self.assertEqual(mac.poll()["completed"], 1)

    def test_capacity_and_delta(self):
        mac = Mac()
        mac.arrive(tx=1000, rx=256)
        mac.irq()
        self.assertEqual((mac.tx_drops, mac.rx_drops), (488, 128))
        self.assertEqual(mac.poll()["drops"], 616)
        self.assertEqual(mac.poll()["drops"], 0)
        self.assertEqual(mac.tx + mac.tx_drops + 128, 1000)
        self.assertEqual(mac.rx + mac.rx_drops, 256)
        with self.assertRaises(ValueError):
            mac.arrive(rx=-1)
        with self.assertRaises(ValueError):
            Mac("c1", 15)
