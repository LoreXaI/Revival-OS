# SPDX-License-Identifier: GPL-2.0
"""Independent UP timelines with preempted, sleeping and missing tasks."""
import unittest
import dispatch

RX = dict(mib=1, start_mono_ns=100, first_ns=20,
          gaps_ns=[3000000]+14*[1000], elapsed_ns=3014100)
ROWS = [
    (30, 2, 7, 3, (5,)),
    (40, 2, 7, 1, (2, 5, 0, 0)),
    (250, 5, 7, 8, (3,)),
    (300, 5, 7, 9, (3,)),
    (1000, 5, 7, 1, (5, 8, 1, 0)),
    (2000, 8, 7, 8, (3,)),
    (3000, 8, 7, 2, (5,)),
    (4000, 8, 7, 9, (3,)),
    (10000, 8, 7, 1, (8, 5, 0, 0)),
    (3000500, 5, 7, 1, (5, 0, 0, 0)),
    (3000600, 0, 7, 1, (0, 5, 0, 0)),
    (3020000, 5, 7, 1, (5, 0, 1, 0))]


def replay(rows=ROWS, rx=RX, **changes):
    h = dict(start=1, end=3030000, reason=1, count=len(rows), mask=64, lost=0)
    return dispatch.report(dict(h, **changes), rows, rx)


class Task(unittest.TestCase):
    def test_exact(self):
        r = replay()
        self.assertEqual((r['inferred_tid'], r['clock_reads']), (5, 18))
        self.assertEqual(r['over2ms'], dict(n=1, elapsed_ns=3000000, current_ns=2991000,
                         blocked_ns=2000, runnable_ns=7000, net_rx_ns=2050, net_rx_current_ns=50,
                         gaps_waiting_runnable=1, gaps_blocked=1))
        self.assertEqual(r['all']['runnable_ns'], 7100)

    def test_closed(self):
        for i in [0, 1, 4, 6, 8, 10, 11]:
            with self.assertRaises(ValueError):
                replay(ROWS[:i]+ROWS[i+1:])
        for changes in (dict(mask=512), dict(lost=1), dict(reason=2), dict(end=2000), dict(count=1)):
            with self.assertRaises(ValueError):
                replay(**changes)

    def test_identity(self):
        for t in (1000, 5000):
            with self.assertRaises(ValueError):
                replay(rx=dict(RX, first_ns=t-100, elapsed_ns=3014000+t))
        with self.assertRaises(ValueError):
            replay(ROWS[:1]+ROWS)
        with self.assertRaises(ValueError):
            replay(ROWS[:8]+[(9000, 5, 7, 2, (5,))]+ROWS[8:])

    def test_multiple_gaps(self):
        self.assertEqual(dispatch._overlap([100, 120, 150, 200],
                         [(2, 15), (50, 105), (119, 190), (200, 201)]), [6, 30, 40])
        with self.assertRaises(ValueError):
            dispatch._overlap([100, 120], [(105, 117), (112, 122)])

    def test_interrupted_clock(self):
        with self.assertRaisesRegex(ValueError, 'inside softirq'):
            replay(rx=dict(RX, elapsed_ns=3014175))
