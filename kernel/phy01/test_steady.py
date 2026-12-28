# SPDX-License-Identifier: GPL-2.0-or-later
"""Synthetic external edge fixtures and an optional immutable ARM926 replay."""
import json
import os
from pathlib import Path
import struct
import unittest

import reduce
import steady


def edge(ns):
    # The array digest represents the stable tuple of array and member identities.
    return dict(steady.TARGET, ns=ns, thread=17, thread_start_ticks=23, minor=0, hz=100,
                level=1, max_sectors=2**35, action='check', healthy=True,
                boot_sha256='1'*64, array_sha256='2'*64)


def raw(mask=80, *, lost=0, stop=1, rate=101, thread=17, minor=0, wake=True,
        include_begin=False, why=1, exit_why=1, max_checked=100, return_io=528, completed_ok=1):
    parts = []

    def emit(t, pid, event, *words, group=5):
        parts.append(struct.pack('<QIHH12I', 10**9+t, pid, group, event, *words, *([0]*(12-len(words)))))

    if include_begin:
        emit(0, thread, 1, 0, 0, 100, 1, 256, 4, 0, 0, 0, 0, 8)
    # ARM32 wraps both jiffies and the sector counter before division.
    emit(1, thread, 6, minor, 0, rate, 10, max_checked, 2**32-100, 0, 0, 400, 1, 400, 1)
    emit(2, thread, 7, minor, 0, why, 0)
    if mask & 64:
        emit(3, thread, 1, thread, 9, 2, 0, group=7)
        if wake:
            emit(500000003, 9, 2, thread, group=7)
        emit(500000008, 9, 1, 9, thread, 0, 0, group=7)
    emit(500000010, thread, 8, minor, 50, exit_why, 0)
    emit(500000011, thread, 2, minor, 50, 0, 400, 1)
    emit(500000012, thread, 3, minor, 50, 128, return_io, 1, 128, 0, 0)
    emit(500000013, 22, 4, minor, 50, 0, 128, completed_ok)
    n = len(parts)
    return struct.pack('<8I4Q', 0x31305950, 1, mask, 0, n, n, lost, stop, 10**9,
                       3*10**9, (stop+1)*10**9, 2) + b''.join(parts)


def anchor(data, mask=80):
    return dict(schema='phy01-steady-1', raw_sha256=steady.sha(data), generation=2,
                mask=mask, before=edge(999999999), after=edge(2000000001))


def run(data, a):
    blob = json.dumps(a).encode()
    return steady.external(data, blob, steady.sha(blob))['result']


class TestSteady(unittest.TestCase):
    def test_external(self):
        for mask in (16, 80):
            data = raw(mask)
            result = run(data, anchor(data, mask))
            self.assertEqual(result['over_limit'], 1)
            w, = result['waits']
            self.assertEqual(w['elapsed_ns'], 500000008)
            self.assertEqual(w['first_request_ns'], w['return_ns']+1)
            self.assertEqual(w['first_work_ns'], w['return_ns']+2)
            self.assertEqual(w['first_done_after_work_ns'], w['return_ns']+3)
            if mask == 80:
                self.assertEqual(w['s7']['ready_ns'], 5)
                self.assertEqual(w['s7']['blocked_ns'], 500000000)
                self.assertEqual(len(w['s7']['wake_cycles']), 1)
            else:
                self.assertIsNone(w['s7'])

    def test_identity(self):
        data = raw()
        for field, value in dict(hz=250, level=5, thread=15, minor=1, max_sectors=123,
                                 thread_start_ticks=0, action='repair', healthy=1, boot_sha256='',
                                 config_sha256='a'*64, notes_sha256='a'*64).items():
            with self.subTest(field=field), self.assertRaises(ValueError):
                a = anchor(data)
                a['before'][field] = a['after'][field] = value
                run(data, a)
        for field, value in dict(array_sha256='f'*64, boot_sha256='e'*64,
                                 thread_start_ticks=999, ns=1999999999).items():
            with self.subTest(field=field), self.assertRaises(ValueError):
                a = anchor(data)
                a['after'][field] = value
                run(data, a)
        for field, value in dict(raw_sha256='a'*64, mask=16, generation=3).items():
            with self.subTest(field=field), self.assertRaises(ValueError):
                run(data, dict(anchor(data), **{field:value}))

    def test_bad_rows(self):
        for opts in (dict(rate=102), dict(lost=1), dict(stop=2), dict(why=3),
                     dict(exit_why=3), dict(thread=19), dict(minor=3), dict(wake=False),
                     dict(max_checked=0), dict(include_begin=True), dict(return_io=527),
                     dict(completed_ok=0)):
            with self.subTest(opts=opts), self.assertRaises(ValueError):
                data = raw(**opts)
                run(data, anchor(data))

    def test_pins(self):
        data = raw()
        with self.assertRaisesRegex(ValueError, 'external seal'):
            steady.external(data, b'{}', '0'*64)
        with self.assertRaisesRegex(ValueError, 'guest pin'):
            steady.replay(data)
        duplicate = b'{"a":1,"a":2}'
        with self.assertRaisesRegex(ValueError, 'duplicate'):
            steady.external(data, duplicate, steady.sha(duplicate))

    def test_censoring(self):
        rows = reduce.decode(raw(), 80, 0)[1]
        for start, end in [(0, 1), (0, 4), (0, 7)]:
            view = steady.analyse(rows[start:end], edge(1), 80)
            if end == 1:
                self.assertTrue(view['open_limiter'])
            elif end == 4:
                self.assertEqual(view['edges'][0]['side'], 'right')
                self.assertFalse(view['waits'])
            else:
                self.assertEqual(view['waits'][0]['until'], 'right_edge')
                self.assertIsNone(view['waits'][0]['first_work_ns'])

    @unittest.skipUnless(os.getenv('SCHED_RAW'), 'requires private ARM926 guest archive')
    def test_replay(self):
        path = Path(os.environ['SCHED_RAW'])/'diag/check.bin'
        raw_data = path.read_bytes()
        views = steady.replay(raw_data)['views']
        self.assertEqual(views['complete']['checked'], 344)
        self.assertEqual(views['without_begin']['legacy_unanchored'], 344)
        self.assertEqual(views['between_waits']['censored'], [('left', 1), ('right', 1)])
        self.assertEqual(views['checkpoint_edges']['censored'], [('left', 3), ('right', 3)])
        self.assertEqual(views['complete']['waits']['1']['repeated_limit_before_work'], 4)
        self.assertEqual(views['complete']['waits']['3']['closed'], 10)
        self.assertEqual(steady.sha(raw_data), steady.GUEST_RAW)


if __name__ == '__main__':
    unittest.main()
