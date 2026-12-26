# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic client cases, no connections."""
import unittest
from .depth import MIB, SHAPE, ZERO, reader, series, budget


def fixture():
    return dict(id='w-0', window_B=0, cipher_id=1, eligible=7, blocked=0,
                max_read=8*MIB, min_credit=1, trace_sha256='a'*64,
                lengths=list(SHAPE), offsets=[8*MIB*i for i in range(7)],
                duration_ns=200, digest=ZERO,
                submit=[1, 2, 45, 50, 105, 110, 150],
                recv=[41, 40, 100, 103, 140, 144, 170],
                sink=[42, 44, 101, 104, 141, 145, 171])


class ClientDepth(unittest.TestCase):
    def test_out_of_order(self):
        r = reader(fixture())
        self.assertEqual(r['recv_order'][:2], [2, 1])
        self.assertEqual(sum(r['outstanding_ns']), 200)
        self.assertEqual(r['max_depth'], 2)
        self.assertEqual(r['margin_ns'], 33)
        self.assertTrue(r['alternating_after_start'])

    def test_one(self):
        r = fixture()
        r.update(submit=[1, 21, 41, 61, 81, 101, 121],
                 recv=[10, 30, 50, 70, 90, 110, 130],
                 sink=[11, 31, 51, 71, 91, 111, 131])
        value = reader(r)
        self.assertEqual(value['max_depth'], 1)
        self.assertFalse(value['alternating_after_start'])
        self.assertIsNone(value['min_MiB_s']['1'])

    def test_invalid(self):
        for change in (dict(cipher_id=0), dict(digest=''), dict(blocked=1),
                       dict(lengths=[MIB]*7), dict(min_credit=0),
                       dict(submit=[1, 2, 3, 50, 105, 110, 150]),
                       dict(recv=[41, 40, 100, 103, 140, 170, 144]),
                       dict(duration_ns=150)):
            with self.assertRaises(ValueError):
                reader(fixture() | change)

    def test_duplicate_or_wrong_plan(self):
        with self.assertRaises(ValueError):
            series([fixture()], [8*MIB], 'w')
        with self.assertRaises(ValueError):
            series([fixture(), dict(fixture(), id='w-1')], [0,0], 'w')

    def test_wrong_budget_source(self):
        with self.assertRaises(ValueError):
            budget(b'{}')
