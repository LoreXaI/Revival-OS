# SPDX-License-Identifier: GPL-2.0
"""Synthetic UP switches including a vector interrupted by the tick."""
import unittest
from periodic import pairs, report, union
import continuity

RX = dict(mib=1, start_mono_ns=100, first_ns=20,
          gaps_ns=[3000000]+14*[1000], elapsed_ns=3014100)
ROWS = [
    (30, 2, 7, 3, (5,)),
    (40, 2, 7, 1, (2, 5, 0, 0)),
    (50, 5, 8, 1, (1, 0, 0)),
    (70, 5, 8, 2, (2, 0, 0)),
    (650, 5, 7, 2, (8,)),
    (1000, 5, 7, 1, (5, 8, 1, 0)),
    (1500, 8, 7, 3, (9,)),
    (2000, 8, 7, 8, (3,)),
    (2500, 8, 8, 1, (2, 0, 0)),
    (2800, 8, 8, 2, (3, 0, 0)),
    (3000, 8, 7, 2, (5,)),
    (4000, 8, 7, 9, (3,)),
    (10000, 8, 7, 1, (8, 9, 0, 0)),
    (10100, 9, 7, 3, (11,)),
    (11000, 9, 7, 1, (9, 5, 1, 0)),
    (3020000, 5, 7, 1, (5, 0, 1, 0)),
    (3030000, 0, 8, 1, (3, 0, 0)),
    (3030100, 0, 8, 2, (4, 0, 0))]


def replay(rows=ROWS, **changes):
    h = dict(start=1, end=3030300, reason=1, count=len(rows), mask=192, lost=0)
    return report(dict(h, **changes), rows, RX, 8)


class Periodic(unittest.TestCase):
    def test_exact(self):
        r = replay()
        self.assertEqual((r['switch_ins'], r['new_direct'], r['new_total']), (1, 1, 2))
        self.assertEqual(r['wakes'][0]['wake_to_next_in_ns'], 350)
        self.assertEqual(r['wakes'][0]['onset_to_wake_ns'], 450)
        self.assertEqual(r['slow_with'], dict(n=1, gap_ns=3000000, excess_ns=1000000,
                         current_ns=9000, created_task_ns=1000, rx_ready_ns=7000,
                         rx_ready_interrupt_ns=1000, rx_blocked_ns=2000,
                         interrupt_ns=2000, net_rx_ns=2000))
        self.assertEqual(union([(3, 4), (1, 5), (5, 6), (9, 10)]), [(1, 6), (9, 10)])

    def test_closed(self):
        for rows in (ROWS[:-2], ROWS[:14]+[(12000, 5, 7, 3, (8,))]+ROWS[14:]):
            with self.assertRaises(ValueError):
                replay(rows)
        for k in (dict(mask=64), dict(reason=2), dict(lost=1)):
            with self.assertRaises(ValueError):
                replay(**k)

    def test_paired(self):
        x = dict(RX, gaps_ns=[3000000]*3+[1000]*12, elapsed_ns=9012100)
        self.assertEqual(pairs(x, 3, 0), [[1, 2], [2, 3]])
        self.assertEqual(pairs(x), [])
        r = continuity.measure([600000]*4095, 1000000)
        self.assertTrue(continuity.probe_cost(r, r, r)['within_envelope'])
        with self.assertRaises(ValueError):
            continuity.probe_cost(r, r, continuity.measure([600000]*255, 1000000))
