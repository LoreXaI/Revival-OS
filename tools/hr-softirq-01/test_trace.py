# SPDX-License-Identifier: GPL-2.0
"""Tests for capture completeness, restart semantics and clock alignment."""
import unittest
import trace as tr


def event(ns, group, code, *args):
    return tr.RECORD.pack(ns, 7, group, code, *args, *([0]*(12-len(args))))


def trace(*records, lost=0, mask=512, mode=1):
    return (tr.HEADER.pack(0x31305950, 2, mask, mode, 32, len(records), lost, 1,
                           1, 20000001, 15000000, 1)+b''.join(records))


def point(t, flags, j=0, left=10, pending=8, mode=1):
    return event(t+1, 7, 10, 1, 0, t, 0, 0, j, 8, pending, left, flags, 11-left, mode)


WAKE = event(9000000, 7, 11, 10, 0, 8)


class Checkpoint(unittest.TestCase):
    def test_jiffy_deadline(self):
        p = tr.report(trace(point(100, 1+256), WAKE))['checkpoints']
        self.assertEqual(p['first_hr_continues'], 1)
        self.assertEqual(p['next_daemon_switch_ns']['unmatched'], 1)

    def test_before_wrap(self):
        p = tr.report(trace(point(2000001, 2+128+512, tr.U32),
                            point(2000004, 19, left=9, pending=0)))['checkpoints']
        self.assertEqual(p['first_hr_stops'], 1)
        self.assertEqual(p['first_excess_ns']['n'], 0)
        self.assertEqual(p['net_rx_actions_per_cycle'], {2: 1})

    def test_hr(self):
        p = tr.report(trace(point(2000002, 2+128+64, tr.U32, mode=2), WAKE,
                            mode=2))['checkpoints']
        self.assertEqual(p['first_excess_ns']['total'], 1)
        self.assertEqual(p['restart'], 0)

    def test_simultaneous(self):
        p = tr.report(trace(point(2000001, 7), WAKE))['checkpoints']
        self.assertEqual(p['gate_eligible'], 0)
        self.assertEqual(p['would_change'], 0)
        self.assertEqual(p['final_reasons_mask31'], {7: 1})

    def test_last(self):
        passes = [point(30-i, 896, tr.U32, i) for i in range(10, 1, -1)]
        p = tr.report(trace(*passes, point(50, 8, tr.U32, 1), WAKE))['checkpoints']
        self.assertEqual(p['restart'], 9)
        self.assertEqual(p['passes_pending'], 10)

    def test_refusals(self):
        for blob in (trace(point(100, 257)), trace(WAKE), trace(point(100, 3), WAKE),
                     trace(point(100, 257), WAKE, lost=1), trace(mask=513)[:-1],
                     trace(point(100, 257), WAKE, mask=64, mode=0),
                     trace(point(100, 257), WAKE, mask=576), trace(point(100, 896, tr.U32)),
                     trace(point(100, 896, tr.U32), point(101, 257), WAKE),
                     trace(point(100, 257), WAKE, event(800, 7, 11, 10, 0, 8))):
            with self.assertRaises(ValueError):
                tr.report(blob)

    def test_align(self):
        record = dict(start_mono_ns=500, gaps_ns=[2100000]+14*[1000], mib=1,
                      first_ns=1, elapsed_ns=2115000)
        blob = trace(point(1500, 257), WAKE)
        gap = tr.report(blob, record)['gaps']['over2ms']
        self.assertEqual(gap['excess_ns'], 100000)
        self.assertEqual(gap['divergence'], 1)
        with self.assertRaises(ValueError):
            tr.report(blob, dict(record, start_mono_ns=14000000))

    def test_ext_only(self):
        blob = trace(event(2, 1, 9, 2, 43), event(3, 1, 7, 2, 65536, 2, 2, 0, 1),
                     mode=0, mask=1)
        port = tr.report(blob)['observed']['ports'][2]
        self.assertEqual(port['counts']['irq']['combination_16'], 1)
        self.assertIn(16, port['irq']['by_combination'])

    def test_bad_restarts_and_vectors(self):
        for blob in (trace(point(100, 896, tr.U32), point(110, 289, 0, 9), WAKE),
                     trace(point(100, 896, tr.U32), point(110, 16, tr.U32-1, 9, 0)),
                     trace(event(50, 7, 8, 3), point(100, 257),
                           event(101, 7, 9, 3), WAKE, mask=576)):
            with self.assertRaises(ValueError):
                tr.report(blob)

    def test_other_context_and_matched_window(self):
        blob = trace(event(1000, 7, 8, 3), event(1500, 7, 9, 3),
                     point(1600, 257), WAKE, event(9000001, 7, 8, 3),
                     event(9000002, 7, 9, 3),
                     event(9000101, 7, 10, 9000000, 0, 9000100, 0, 1, 0,
                           8, 0, 10, 16, 1, 1), mask=576)
        p = tr.report(blob)['checkpoints']
        self.assertEqual(p['next_vector'][3]['other_context'], 1)
        self.assertEqual(p['next_daemon_switch_ns']['unmatched'], 1)
        record = dict(start_mono_ns=500, gaps_ns=[1000000]*2+[2100000]+12*[1000],
                      mib=1, first_ns=1, elapsed_ns=4113000)
        self.assertEqual(tr.report(blob, record)['gaps']['matched_2ms'],
                         dict(n=1, before=1, inside=0))

    def test_tick_gap(self):
        bounds = [1, 20000001], [3, 20000003]
        p = tr.distribution._phase([4], bounds)
        self.assertEqual((p['long_tick_gap'], p['n']), (1, 0))
