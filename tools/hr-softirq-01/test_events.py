# SPDX-License-Identifier: GPL-2.0
"""Offline, synthetic ABI 2 and H3 driver path checks."""
import unittest

import events as ev


def poll(start=15, budget=64, work=8, rx=8, tx=3, refill=8, flags=4,
         pending=0, forced=0):
    return [2, budget, work, rx, tx, refill, start & ev.U32, start >> 32,
            flags, 0, pending, forced]


def record(ns, key, args, pid=5):
    return ns, pid, *key, args


IRQ = (1, 9)
CAUSE = (1, 7)
KICK = (1, 16)
ERR = (2, 10)
SWITCH = (7, 1)
WAKE = (7, 2)
ENTER = (7, 8)
EXIT = (7, 9)
POLL = (9, 1)
MASK = 0x80006


class TestNIC(unittest.TestCase):
    def invalid(self, key, args):
        with self.assertRaises(ValueError):
            ev.decode(*key, args)

    def test_padding(self):
        for args in ([1], [1, 2, 0], [1, 2, 1] + [0]*9, [0, 1],
                     [1, -1], [1, 2**32], [1, False]):
            self.invalid(IRQ, args)
        self.invalid((1, 4), [2, 0, 9])  # v1-only write probe
        self.assertEqual(ev.decode(*IRQ, [1, 2]+[0]*10)['irq'], 2)

    def test_combinations(self):
        for bits in range(16):
            c = ((bits & 1) << 19) | (bits & 4) | (2 if bits & 10 else 0)
            x = ((bits & 2) >> 1) | ((bits & 8) << 13)
            records = [record(1, IRQ, [2, 43]),
                       record(2, CAUSE, [2, 65536, c, MASK, x, 1, 0])]
            counts = ev.nic_counts(records)[2]['irq']
            self.assertEqual(counts[f'combination_{bits}'], 1)
            self.assertEqual(counts['irq_none'], int(bits == 0))

    def test_poll_cause_and_command(self):
        args = [2, 0, MASK, MASK, 0x80000081, 0, 1]
        r, = ev.irq_causes([record(1, CAUSE, args)])
        self.assertEqual((r['via_irq'], r['tx_end_mask'], r['tx_end_work_mask'],
                          r['tx_completion_mask'], r['link_phy_bits']), (0, 1, 0, 129, 0))
        self.assertNotIn('irq', r)

    def test_invalid_cause(self):
        for args in ([2, 1, 0, MASK, 0, 1, 0], [2, 0, 2, MASK, 1, 0, 1],
                     [2, 0, 4, MASK, 1, 0, 0], [2, 0, 0, MASK, 0, 0, 0],
                     [2, 0, 8, MASK, 0, 0, 0]):
            self.invalid(CAUSE, args)
        a = record(1, IRQ, [3, 43])
        b = record(2, CAUSE, [2, 65536, 0, MASK, 0, 1, 0])
        for rows in ([a], [b], [a, b], [a, a]):
            with self.assertRaises(ValueError):
                ev.irq_causes(rows)

    def test_kicks(self):
        rows = [record(i, KICK, [2, 0, n, 0, 0]) for i, n in enumerate((2, 1, 3, 2, 0))]
        self.assertEqual(ev.nic_counts(rows)[2]['kicks'],
                         dict(calls=5, pointer_equal=2, already_active=1,
                              enable_issued=1, unknown=1))
        self.invalid(KICK, [2, 0, 4, 0, 0])
        self.invalid(KICK, [2, 8, 1, 0, 0])

    def test_error_wrap(self):
        for code in range(4):
            args = [2, 0, 127, 124, 1600, 65535, (1 << 26) | 2*code | 1,
                    128, 1, 0, 0, 124]
            d = ev.decode(*ERR, args)
            self.assertEqual((d['first'], d['last'], d['code_bits'], d['refill_debt'],
                              d['subtype_confirmed']), (False, True, code, 4, False))
        for index, value in ((6, 0), (6, 0x80000001), (7, 0), (8, 0), (10, 1), (11, 0)):
            bad = args.copy()
            bad[index] = value
            self.invalid(ERR, bad)

    def test_credits(self):
        for args in [poll(tx=64, flags=1), poll(refill=64, flags=1, pending=1),
                     poll(tx=64, refill=63, flags=3, pending=1)]:
            d = ev.decode(*POLL, args)
            self.assertEqual((d['returned'], d['rx'], d['completed']), (64, 8, False))
        for args in [poll(flags=1), poll(flags=5, tx=64),
                     poll(flags=6, refill=64), poll(rx=9), poll(forced=1),
                     poll(budget=8), poll(flags=8), poll(tx=65)]:
            self.invalid(POLL, args)

    def test_netpoll_and_link(self):
        for flags in [0, 2]:
            d = ev.decode(*POLL, poll(budget=0, work=0, rx=0, tx=0, refill=0, flags=flags))
            self.assertFalse(d['full_budget'])
        d = ev.decode(*POLL, poll(2**33+2, work=64, rx=63, flags=0, forced=100))
        self.assertEqual((d['start_ns'], d['link_events'], d['tx_forced']),
                         (2**33+2, 1, 100))

    def test_actions(self):
        rows = [record(10, ENTER, [3]), record(20, POLL, poll()),
                record(25, POLL, poll(21)), record(29, EXIT, [3]),
                record(31, ENTER, [3]), record(32, EXIT, [3]),
                record(36, POLL, poll(33))]
        summary = ev.net_rx_actions(rows)
        self.assertEqual([x['poll_count'] for x in summary['actions']], [2, 0])
        self.assertEqual(summary['outside'][0]['duration_ns'], 3)
        self.assertEqual(ev.nic_counts(rows)[2]['work']['duration_ns'], 12)
        for bad in (rows[:3], rows[1:], [rows[0], rows[0]], [record(10, POLL, poll())],
                    [rows[0], record(20, POLL, poll(9)), rows[3]],
                    [rows[0], record(29, EXIT, [4])]):
            with self.assertRaises(ValueError):
                ev.net_rx_actions(bad)


class TestCore(unittest.TestCase):
    def test_loss(self):
        for f in (ev.ticks, ev.net_rx_actions, ev.irq_causes, ev.nic_counts):
            with self.assertRaises(ValueError):
                f([], lost=1)

    def test_tick_wrap(self):
        rows = [record(i, (8, i % 2 + 1), [j, 0, 0])
                for i, j in enumerate((ev.U32, 0, 0, 1))]
        self.assertEqual(len(ev.ticks(rows)), 2)
        for bad in (rows[:1], rows[1:], rows + rows, rows[2:] + [record(5, (8, 1), [2, 0, 0])],
                    [record(0, (8, 1), [1, 0, 1]), rows[1]]):
            with self.assertRaises(ValueError):
                ev.ticks(bad)

    def test_task(self):
        rows = [record(0, WAKE, [5]), record(1, SWITCH, [5, 6, 1, 0]),
                record(6, WAKE, [5], 6), record(10, SWITCH, [6, 5, 0, 0], 6),
                record(15, SWITCH, [5, 6, 1, 1]),
                record(20, SWITCH, [6, 5, 0, 0], 6), record(21, IRQ, [2, 43])]
        d = ev.scheduler(rows, 5)
        self.assertEqual((d['ready_ns'], d['blocked_ns'], d['on_cpu_span_ns'],
                          d['wakes_while_current']), (9, 5, 7, 1))
        for bad in (rows[:2]+rows[3:], rows[:3]+rows[2:], rows[:3], []):
            with self.assertRaises(ValueError):
                ev.scheduler(bad, 5)


if __name__ == '__main__':
    unittest.main()
