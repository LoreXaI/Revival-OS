# SPDX-License-Identifier: GPL-3.0-or-later
"""Deterministic negative and progress cases for the MEM-03 P contract."""
import unittest

from mem03.multi_lifetime import Batch, ZERO, audit


BAD = ZERO[:2048] + b'\x08' + ZERO[2049:]


def ready(m, i, data=ZERO, *, slot=None):
    k = m.submit(i if slot is None else slot, i, i*4096)
    m.returned(k)
    m.complete(k, data)
    with m.cleanup():
        m.callback(k)
    m.visible(k)
    return k


class Multi(unittest.TestCase):
    def test_interleavings(self):
        self.assertEqual(audit(), dict(orders=447, drained=1788, stops=7546,
                                       held_pages=12578))

    def test_geometry(self):
        for q, b, slots in ((4, 4, 4), (8, 8, 8), (2, 3, 8), (2, 1, 1), (2, 1, 9)):
            with self.assertRaises(ValueError):
                Batch(q, b, slots=slots)
        with self.assertRaises(ValueError):
            Batch(1, 2, slots=2, wait=64, watchdog=64)

    def test_scope_and_identity(self):
        m = Batch(2, 1, slots=2)
        for kw in (dict(level=6), dict(level=4), dict(members=4), dict(healthy=False), dict(action="write"),
                   dict(action="repair"), dict(action="rebuild"), dict(reshape=True)):
            with self.assertRaisesRegex(ValueError, "scope"):
                m.submit(0, 0, 0, **kw)
        with self.assertRaisesRegex(ValueError, "offset"):
            m.submit(0, 0, 1)
        ready(m, 0)
        for i, offset in ((0, 4096), (1, 0)):
            with self.assertRaisesRegex(ValueError, "duplicate stripe"):
                m.submit(1, i, offset)
        m.drain()
        self.assertEqual(m.audit()["release"], 1)

    def test_one_irq_two_equal_errors_do_not_cancel(self):
        m = Batch(2, 2, slots=2, wait=8)
        a = m.submit(0, 100, 4096)
        m.advance()
        b = m.submit(1, 50, 8192)
        with self.assertRaisesRegex(ValueError, "FIFO"):
            m.complete(b)
        for key in (a, b):
            m.returned(key)
            m.complete(key, BAD)
        with m.cleanup():
            with self.assertRaisesRegex(ValueError, "cleanup order"):
                m.callback(b)
            for key in (a, b):
                m.callback(key)
                m.visible(key)
        m.advance()
        m.drain()
        stats = m.audit()
        self.assertEqual((stats["irq"], stats["callbacks"], stats["wake"]), (1, 2, 1))
        self.assertEqual([(j.ident, j.offset, j.end-j.start, j.result)
                          for j in m.history.values()],
                         [(100, 4096, 2, "mismatch"), (50, 8192, 1, "mismatch")])

    def test_two_releases_are_not_visibility(self):
        m = Batch(1, 1, slots=1)
        k = m.submit(0, 0, 0)
        m.complete(k)
        with m.cleanup():
            m.callback(k)
            with self.assertRaisesRegex(ValueError, "duplicate callback"):
                m.callback(k)
        with self.assertRaisesRegex(ValueError, "mapping"):
            m.visible(k)
        m.returned(k)
        with self.assertRaisesRegex(ValueError, "duplicate return"):
            m.returned(k)
        m.begin(already_active=True)
        with self.assertRaisesRegex(ValueError, "no budget or work"):
            m.scan()
        m.visible(k)
        with self.assertRaisesRegex(ValueError, "duplicate"):
            m.visible(k)
        with self.assertRaisesRegex(ValueError, "stranded"):
            m.park()
        with m.cleanup("poll"):
            with self.assertRaisesRegex(ValueError, "unsafe scan"):
                m.scan()
            with self.assertRaisesRegex(ValueError, "submission"):
                m.submit(0, 1, 4096)
        m.scan()
        m.park()
        self.assertEqual(m.audit()["release"], 1)

    def test_completion_at_park_boundary(self):
        for before in (False, True):
            m = Batch(2, 1, slots=2)
            ready(m, 0)
            m.begin()
            m.scan()
            if before:
                ready(m, 1)
                with self.assertRaisesRegex(ValueError, "budget"):
                    m.scan()
            m.park()
            if not before:
                ready(m, 1)
            m.drain()
            self.assertEqual(m.audit()["wake"], 1 if before else 2)
            self.assertEqual(m.groups, [1, 1])

    def test_unreachable_threshold_and_tail(self):
        for q in (1, 2):
            for batch in (4, 8):
                m = Batch(q, batch, wait=5, slots=8)
                for i in range(q):
                    ready(m, i)
                with self.assertRaisesRegex(ValueError, "credit"):
                    ready(m, q)
                m.advance(4)
                self.assertFalse(m.runnable)
                m.advance()
                m.drain()
                self.assertEqual(m.groups, [q])
                self.assertEqual(m.audit()["deadline"], 1)

    def test_early_credit_not_page_reuse_and_bounded_turn(self):
        m = Batch(1, 8, slots=8, wait=7, early_credit=True, quantum=3)
        for i in range(8):
            ready(m, i)
        with self.assertRaisesRegex(ValueError, "slot"):
            ready(m, 8, slot=0)
        m.drain()
        self.assertEqual((m.groups, m.counts["wake"]), ([3, 3, 2], 1))
        self.assertEqual((m.counts["peak_pages"], m.counts["peak_dma"]), (8, 1))
        for i in range(8, 11):
            ready(m, i, slot=i-8)
            m.advance(2)
        self.assertFalse(m.runnable)
        m.advance()  # The first result has waited seven ticks, the third only three.
        m.drain()
        self.assertEqual(m.audit()["turns"], [3, 3, 2, 3])

    def test_many_slot_generations_and_stale_callback(self):
        m = Batch(1, 1, slots=1)
        stale = ready(m, 0)
        m.drain()
        for i in range(1, 258):
            key = ready(m, i, slot=0)
            with self.assertRaisesRegex(ValueError, "stale"):
                m.callback(stale)
            m.drain()
            stale = key
        self.assertEqual(stale, (0, 258))
        self.assertEqual(m.audit()["release"], 258)

    def test_lost_irq_polled_or_quarantined(self):
        for recover in (True, False):
            m = Batch(1, 1, slots=1, watchdog=4)
            key = m.submit(0, 0, 0)
            m.returned(key)
            m.complete(key)
            m.advance(3 if recover else 4)
            with m.cleanup("poll" if recover else "irq"):
                m.callback(key)
            if recover:
                m.visible(key)
                m.drain()
                self.assertEqual(m.audit()["poll"], 1)
            else:
                with self.assertRaisesRegex(ValueError, "failed visibility"):
                    m.visible(key)
                self.assertEqual(m.audit()["held"], 1)
                self.assertEqual(m.history[key].result, "timeout")

    def test_error_in_middle_cannot_be_a_mismatch(self):
        m = Batch(2, 2, slots=4)
        a = ready(m, 0, BAD)
        m.begin()
        m.scan()
        b = m.submit(1, 1, 4096)
        c = m.submit(2, 2, 8192)
        m.complete(b, None)
        m.complete(c, BAD)
        with m.cleanup():
            m.callback(b)
            m.callback(c)
        m.returned(b)
        m.returned(c)
        self.assertEqual([m.history[k].result for k in (a, b, c)],
                         ["mismatch", "dma_error", "stopped"])
        self.assertEqual(m.audit()["held"], 2)
        with self.assertRaisesRegex(ValueError, "submission"):
            ready(m, 3)

    def test_stalled_worker_is_not_success(self):
        m = Batch(1, 1, slots=1)
        key = ready(m, 0)
        with self.assertRaisesRegex(ValueError, "unfinished"):
            m.audit()
        m.advance(m.watchdog)
        self.assertEqual(m.history[key].result, "timeout")
        self.assertEqual(m.audit()["held"], 1)

    def test_inline_before_return_only(self):
        m = Batch(1, 1, slots=1)
        k = m.submit(0, 0, 0, inline=True)
        with self.assertRaisesRegex(ValueError, "inline callback"):
            m.returned(k)
        m.callback(k, cpu_data=BAD)
        m.returned(k)
        m.visible(k)
        m.drain()
        self.assertEqual(m.audit().get("irq", 0), 0)
        self.assertEqual(m.history[k].result, "mismatch")


if __name__ == "__main__":
    unittest.main()
