"""Cross-check invariants with direct sequences independent of the dataset writer."""
from itertools import permutations
import unittest

from campaign import run
from edma import COAL, DONE, ERR, Controller, Violation
from progress import controls, error_recovery, race, settle


class Edma(unittest.TestCase):
    def test_hot_path(self):
        for kind in ("pcie", "soc"):
            for count, usecs in ((0, 0), (2, 50), (255, 111848)):
                c = Controller(kind, count, usecs)
                for p in (0, 1):
                    for tag in range(31):
                        c.issue(p, tag)
                    c.fetch(p, 7)
                    self.assertEqual(c.ports[p].req_out, 7)
                    c.verify()
                    for tag in reversed(range(31)):
                        c.post(p, tag)
                settle(c)
                self.assertEqual(c.batch, [62])
                self.assertEqual((c.reads, c.writes), (62+2+4, 62+1+2))
                self.assertEqual(c.irq_locks, 1)
                self.assertEqual(c.work, [(6, 3, 62)])

    def test_order_and_wrap(self):
        c = Controller()
        for order in permutations(range(5)):
            for tag in range(5):
                c.issue(0, tag, write=tag % 2 == 0)
            for tag in order:
                c.post(0, tag)
                c.verify()
            settle(c)
            c.admin(0, "flush")
            with self.assertRaises(Violation):
                c.issue(0, 0)
            c.finish_admin(0)
            self.assertFalse(c.ports[0].dirty)
        self.assertEqual(c.persisted, 360)
        self.assertEqual(c.ports[0].req_in, 600 % 32)
        self.assertEqual(c.ports[0].rsp_out, 600 % 32)

    def test_admin_barrier_failure(self):
        c = Controller()
        c.issue(0, 0, write=True)
        c.post(0, 0)
        settle(c)
        c.admin(0, "smart")
        c.finish_admin(0)
        c.admin(0, "flush")
        c.finish_admin(0, ok=False)
        self.assertEqual((c.persisted, c.flushes), (0, 0))
        self.assertEqual(c.ports[0].dirty, {1})
        with self.assertRaises(Violation):
            c.issue(0, 0)
        c.recover(0)
        c.issue(0, 0)
        c.post(0, 0)
        settle(c)
        self.assertEqual(c.persisted, 0)

    def test_count_shared_between_ports(self):
        c = Controller("pcie", 2, 50)
        self.assertEqual(c.hw_mask & 0x1ff, 0x155)
        self.assertEqual(c.sw_mask & 0x1ff, 0x1ff)
        c.issue(0, 0)
        c.post(0, 0)
        self.assertEqual(c.main, DONE)
        self.assertIsNone(c.route.next_us())
        c.now = 12
        c.issue(3, 0)
        c.post(3, 0)
        self.assertEqual(c.main, COAL | DONE | (DONE << 6))
        self.assertEqual(c.route.next_us(), 15)
        settle(c)
        self.assertEqual(c.wait, [15, 3])
        self.assertEqual(c.last_ack, (~0x919) & 0xffffffff)

    def test_timer_and_error(self):
        for kind in ("pcie", "soc"):
            c = Controller(kind, 4, 100)
            c.issue(0, 0)
            c.post(0, 0)
            c.now = 99
            c.expire()
            self.assertIsNone(c.route.next_us())
            c.now = 100
            c.expire()
            self.assertEqual(c.route.next_us(), 100 + c.route.delay_us())
            settle(c)
            c.issue(1, 0)
            c.post(1, 0, ok=False)
            self.assertTrue(c.main & (ERR << 2))
            self.assertLess(c.route.next_us(), c.deadline)

    def test_transient_cpu_unavailable(self):
        c, times, _, _ = run("pcie", "C", list(range(124)), 31, active=4,
                              mask_until=300, verify=True)
        self.assertEqual(c.batch, [124])
        self.assertEqual(max(times), 303)
        self.assertEqual([p.peak for p in c.ports], [31]*4)

    def test_progress(self):
        self.assertEqual(len(list(controls())), 7)
        for kind in ("soc", "pcie"):
            for phase in ("main", "ack", "index"):
                race(kind, "B", phase, False, 7, True)
                error_recovery(kind, "D", phase, False)
        error_recovery("pcie", "E", None, True)


if __name__ == "__main__":
    unittest.main()
