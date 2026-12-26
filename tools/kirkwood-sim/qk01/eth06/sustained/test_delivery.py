# SPDX-License-Identifier: GPL-3.0-or-later
import unittest
from .test_depth import fixture
from .delivery import decompose, pair, MIB


class Partition(unittest.TestCase):
    def setUp(self):
        self.one = fixture() | dict(id='b', window_B=8*MIB, trace_sha256='b'*64,
            submit=[1,21,41,61,81,101,121], recv=[10,30,50,70,90,110,130],
            sink=[11,31,51,71,91,111,131])

    def test_partition(self):
        result = pair([fixture(),self.one])
        self.assertTrue(result['sign_matches'])
        first,second = result['decomposition']
        self.assertEqual(first['predecessor_pending_ns'][:2],[0,1])
        self.assertEqual(first['early_ns'][1],2)
        self.assertEqual(first['parts_ns'][1],[0,0,2])
        self.assertEqual(second['parts_ns'][1],[10,9,1])
        self.assertEqual(sum(map(sum,second['parts_ns'])),131)

    def test_exclude(self):
        for rows in ([self.one,fixture()], [fixture(),fixture()],
                     [fixture(),self.one | dict(trace_sha256='a'*64)],
                     [fixture(),self.one | dict(window_B=0)],
                     [fixture(),self.one | dict(eligible=6)]):
            with self.assertRaises(ValueError):
                pair(rows)

    def test_invalid_clock(self):
        with self.assertRaises(ValueError):
            decompose(self.one | dict(sink=[11,30,39,71,91,111,131]))
