# SPDX-License-Identifier: GPL-2.0
"""Synthetic distributions, including simultaneous causes and delayed ticks."""
import json
import unittest

from distribution import report
from test_events import CAUSE, ENTER, EXIT, IRQ, KICK, MASK, POLL, poll, record


def hardware(t, port=2):
    return [record(t, IRQ, [port, 43]),
            record(t+5, CAUSE, [port, 65536, MASK, MASK, 0x10001, 1, 0])]


class TestDistribution(unittest.TestCase):
    def test_histograms(self):
        rows = (hardware(100) + hardware(108, 3) + hardware(192100)
                + hardware(388100) + hardware(572100))
        rows += [record(572200, CAUSE, [2, 0, 4, MASK, 0, 0, 0])]
        info = report(rows)
        json.dumps(info, sort_keys=True, allow_nan=False)
        self.assertFalse(info['observed_s9'])
        self.assertNotIn('poll_count', info['net_rx'])
        irq = info['ports'][2]['irq']
        gaps = irq['by_combination'][15]['gaps_ns']
        self.assertEqual(gaps['bins'], [(184000, 1), (192000, 1), (200000, 1)])
        self.assertEqual(gaps['within_8us_of_192us'], 3)
        self.assertEqual(irq['hardirq']['rx_mask']['n'], 4)
        self.assertEqual(irq['nonempty_poll']['n'], 1)
        self.assertEqual(info['ports'][3]['irq']['hardirq']['all']['n'], 1)

    def test_tick_bounds(self):
        rows = (hardware(1) + [record(20, (8, 1), [8, 0, 0])]
                + hardware(22) + [record(30, (8, 2), [9, 0, 0])]
                + hardware(40) + [record(10000020, (8, 1), [9, 0, 0]),
                                  record(10000030, (8, 2), [10, 0, 0])]
                + hardware(10000040) + [record(20000020, (8, 1), [10, 0, 0]),
                                        record(20000030, (8, 2), [11, 0, 0])]
                + hardware(20000040))
        phase = report(rows)['ports'][2]['irq']['hardirq']['all']['phase_10ms']
        self.assertEqual((phase['outside'], phase['overlap'], phase['n']), (2, 1, 2))
        self.assertAlmostEqual(phase['resultant'], 1.0)

    def test_all_polls(self):
        rows = [record(10, ENTER, [3]),
                record(21, POLL, poll(12, rx=16, work=16)),
                record(30, POLL, poll(22, rx=15, work=15)),
                record(50, EXIT, [3])]
        info = report(rows)
        p = info['ports'][2]['poll']
        self.assertEqual(p['rx']['within_1_of_16'], 2)
        self.assertEqual(p['rx']['exactly_16'], 1)
        self.assertEqual(p['duration_ns']['total'], 17)
        self.assertEqual(info['net_rx']['duration_ns']['total'], 40)
        self.assertEqual(info['net_rx']['poll_count']['bins'], [(2, 1)])
        self.assertEqual(info['net_rx']['poll_rx']['bins'], [(31, 1)])

    def test_kick_time(self):
        rows = [record(2**32+i*5, KICK, [2, 1, i, 2, 1]) for i in [1, 2, 3]]
        rows.append(record(2**32+75, KICK, [2, 1, 3, 0, 0]))
        k = report(rows)['ports'][2]['kicks']
        self.assertEqual(k['enable_issued']['calls'], 2)
        self.assertEqual(k['enable_issued']['no_start'], 1)
        self.assertEqual(k['enable_issued']['inclusive_ns']['total'], 13)
        self.assertEqual(k['pointer_equal']['inclusive_ns']['total'], 8)
        self.assertEqual(k['already_active']['inclusive_ns']['total'], 3)
        self.assertNotIn('max', k['unknown']['inclusive_ns'])

    def test_invalid(self):
        for rows in ([record(10, KICK, [2, 1, 1, 11, 0])],
                     hardware(1)[:1], hardware(20)+hardware(1)):
            with self.assertRaises(ValueError):
                report(rows)
        with self.assertRaises(ValueError):
            report([], lost=2)


if __name__ == '__main__':
    unittest.main()
