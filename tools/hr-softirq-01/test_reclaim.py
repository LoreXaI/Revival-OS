# SPDX-License-Identifier: GPL-2.0
"""Synthetic S1/S9 examples on both sides of the completion boundary."""
import json
import unittest

import reclaim
from test_events import CAUSE, IRQ, MASK, POLL, poll, record


def cause(ns, bits, *, irq=True, port=2, hard=None):
    main = (bits & 4) | ((bits & 1) << 19) | (2 if bits & 10 else 0)
    ext = ((bits & 2) >> 1) | ((bits & 8) << 13)
    owner = int(irq if hard is None else hard) << 16
    entry = [record(ns, IRQ, [port, 41+port])] if irq else []
    return entry + [record(ns+1, CAUSE, [port, owner, main, MASK, ext, int(irq), 0])]


def end(ns, tx=0, rx=0, *, port=2, flags=4, forced=0):
    a = poll(ns-10, work=rx+bool(forced), rx=rx, tx=tx, refill=rx, forced=forced, flags=flags)
    a[0] = port
    return record(ns, POLL, a)


def at(rows):
    data = reclaim.report(rows)
    json.dumps(data, sort_keys=True, allow_nan=False)
    assert not data['counterfactual_identifiable']
    return data['ports'][2]


class TestReclaim(unittest.TestCase):
    def test_pure_rx_then_completion(self):
        rows = [end(15, 2)] + cause(20, 4) + cause(36, 2, irq=False) + [end(40, 6, 8)]
        r = at(rows)
        self.assertEqual(r['by_profile']['left_edge']['tx_reclaimed'], 2)
        self.assertEqual(r['by_profile']['rx_only']['tx_reclaimed'], 6)
        self.assertEqual(r['by_profile']['rx_only']['polls_finding_tx'], 1)
        self.assertEqual(r['rx_only_share_of_observed_reclaim'], 0.75)

    def test_coincidences(self):
        rows = ([end(15)] + cause(18, 6) + [end(36, 3, 5)] +
                cause(40, 2) + [end(58, 4)] + cause(60, 9) + [end(80, forced=33)])
        r = at(rows)
        self.assertEqual(r['by_profile']['rx_tx']['tx_reclaimed'], 3)
        self.assertEqual(r['by_profile']['tx_only']['tx_reclaimed'], 4)
        self.assertEqual(r['by_profile']['other']['tx_forced'], 33)
        self.assertEqual(r['totals']['tx_reclaimed'], 7)
        self.assertEqual(r['fresh_by_cause_bits'][9]['tx_forced'], 33)

    def test_end_does_not_explain_completion(self):
        rows = [end(15)] + cause(17, 5) + [end(35, 6, 7)]
        r = at(rows)
        self.assertEqual(r['by_profile']['uncertain']['tx_reclaimed'], 6)
        self.assertEqual(r['overlapping_reasons']['no_tx_completion_evidence'], 1)

    def test_full_credit_and_repoll(self):
        for trigger in (end(36, 64, flags=1), end(36, 1, 64, flags=0)):
            rows = [end(15)] + cause(17, 6) + [trigger, end(56, 7)]
            self.assertEqual(at(rows)['by_profile']['repoll']['tx_reclaimed'], 7)
            self.assertTrue(at(rows[:-1])['right_edge']['repoll_possible'])

    def test_repoll_without_internal_collection(self):
        rows = [end(15, 64, flags=1), end(30, 2)] + cause(32, 2) + [
            end(46, 64, flags=1)] + cause(60, 2, irq=False) + [end(65, 7)]
        r = at(rows)['by_profile']['repoll']
        self.assertEqual((r['tx_reclaimed'], r['reclaimed_without_new_cause']), (9, 2))

    def test_missing_and_unpaired(self):
        rows = [end(15), end(35, 6)] + cause(37, 4)
        r = at(rows)
        self.assertEqual(r['by_profile']['missing']['tx_reclaimed'], 6)
        self.assertEqual(r['right_edge']['unmatched_irqs'], 1)
        self.assertFalse(at(cause(10, 4))['observed_s9'])
        self.assertIsNone(at([end(10)])['rx_only_share_of_observed_reclaim'])
        self.assertEqual(at([end(10)] + cause(12, 4, irq=False))['right_edge']
                         ['unmatched_poll_causes'], 1)

    def test_irq_inside_poll_marks_both(self):
        for t in (29, 34, 39):
            rows = ([end(15)] + cause(17, 4) + cause(t, 2) + [end(40, 2, 1), end(56, 5)])
            r = at(rows)
            self.assertEqual(r['by_profile']['uncertain']['tx_reclaimed'], 7)
            self.assertEqual(r['by_profile']['rx_only']['polls'], 0)
            self.assertTrue(at(rows[:-1])['right_edge']['last_irq_crossed'])

    def test_cross_port(self):
        rows = ([end(15), end(16, 5, port=3)] + cause(19, 2, port=3) +
                cause(22, 4) + cause(34, 2, irq=False) + [end(40, 8, 1), end(55, 9, port=3)])
        r = reclaim.report(rows)['ports']
        self.assertEqual(r[2]['by_profile']['rx_only']['tx_reclaimed'], 8)
        self.assertEqual(r[3]['by_profile']['tx_only']['tx_reclaimed'], 9)

    def test_other_sources(self):
        for rows in ([end(15)] + cause(17, 4) + cause(19, 2),
                     [end(15)] + cause(18, 4, hard=False),
                     [end(15, flags=6)] + cause(19, 4),
                     [end(15, flags=0)], [end(15)] + cause(19, 2, irq=False)):
            self.assertEqual(at(rows + [end(40)])['by_profile']['uncertain']['polls'], 1)

    def test_invalid(self):
        for rows in ([end(3)], [end(10), end(17)], cause(15, 4)[:1], cause(15, 4)[1:]):
            with self.assertRaises(ValueError):
                at(rows)
        with self.assertRaises(ValueError):
            reclaim.report([], lost=1)


if __name__ == '__main__':
    unittest.main()
