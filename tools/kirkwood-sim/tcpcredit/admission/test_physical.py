# SPDX-License-Identifier: GPL-3.0-or-later
"""Boundary cases for the supplementary TCP-CREDIT-03 reduction."""
import unittest
from .physical import first_pending, histogram, poll_summary, ring


class TestReduction(unittest.TestCase):
    def test_inclusive_lower_exclusive_upper(self):
        h = histogram([1599999,1600000,1999999,2000000])
        self.assertEqual((h['count'],h['ns_1600us_to_lt_2ms'],h['ge_2ms']), (4,2,1))

    def test_preliminary_false_positive_is_marked(self):
        # Both self-wakes precede switch-out. Only the last 2 ns are actually ready.
        rows = [(1, 3, 7, 2, (3,)), (9, 3, 7, 2, (3,)),
                (2000001, 3, 7, 1, (3,4,0,0)), (2000003, 4, 7, 1, (4,3,0,0)),
                (3000000, 3, 7, 1, (3,4,1,0)), (3000001, 4, 7, 2, (3,)),
                (3000009, 4, 7, 1, (4,3,0,0))]
        self.assertEqual(first_pending(rows, 3), [(1,True,2000003),(3000001,False,3000009)])

    def test_action_and_work_are_distinct(self):
        def poll(rx):
            return dict(rx=rx, refilled=rx, work_rx_refill=0, full_budget=False,
                        ifindex=2, duration_ns=100, oom=0)
        s = poll_summary(dict(actions=[dict(poll_count=2,polls=[poll(10),poll(3)]),
                                       dict(poll_count=1,polls=[poll(0)])],outside=[]))
        self.assertEqual((s['actions_with_rx'],s['net_rx'],s['polls_with_rx'],s['polls']), (1,2,2,3))
        self.assertEqual((s['rx'], s['refilled']), (13,13))

    def test_no_service_and_refill_lag(self):
        self.assertEqual(ring(12304*128,0,12304,0)['losses'], 0)
        self.assertEqual(ring(12304*128+1,0,12304,0)['losses'], 1)
        self.assertEqual(ring(1800000,0,12304,0)['losses'],19)
        self.assertEqual(ring(1800000,0,12304,0,phase_ns=12303)['losses'],18)
        self.assertEqual(ring(1800000,0,49216,0)['losses'],0)
        self.assertEqual(ring(1800000,112,12304,32)['losses'],5)
        self.assertEqual(ring(1800000,112,12304,32,True)['losses'],25)
        with self.assertRaises(ValueError):
            ring(1800000,129,12304,8)
