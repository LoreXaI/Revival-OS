# SPDX-License-Identifier: GPL-3.0-or-later
import json
from itertools import combinations
from math import comb
from random import Random
import unittest

from . import period, transfer, memory


class Intervals(unittest.TestCase):
    def test_runs(self):
        self.assertEqual(period.runs([2,4,4,0,2]+[1]*44,2), ([(3,1),(1,0)],[2,5]))
        for data in ([0]*48,[-1]+[0]*48,[None]*49):
            with self.assertRaises(ValueError):
                period.runs(data,2)

    def test_spacing(self):
        for i in range(50):
            exact=period.place([(1,0)]*25,Random(i))
            self.assertEqual(exact, list(range(1,50,2)))
            self.assertEqual(period.place([(49,48)],Random(i)),[49])

    def test_exact(self):
        # Exhaust the compressed grid independently, including end placements.
        for runs in ([(1,0)]*2,[(9,3)]*4):
            n, (size,delta)=len(runs),runs[0]
            m=50-n*size
            good=sum(period.score([x+size*i+delta+1 for i,x in enumerate(v)],8)==n
                     for v in combinations(range(m),n))
            self.assertEqual(period.equal_runs_tail(runs,8,n),good/comb(m,n))
        self.assertIsNone(period.equal_runs_tail([(1,0),(2,0)],8,2))

    def test_controls(self):
        data=list(period.sources())
        self.assertEqual(len(data),16)
        b04,b05=[row for row in data if row[2]=='2']
        self.assertEqual(period.runs(b04[3],200000000)[1],[10,18,26,34,42,45])
        self.assertEqual(period.runs(b05[3],150000000)[1],list(range(7,48,8)))

    def test_abi(self):
        forecast=transfer.forecast()
        self.assertEqual(forecast['cold_six_B'],50752)
        memory_data=json.loads((transfer.PUBLIC/'memory.json').read_bytes())
        self.assertEqual(list(memory.predict(768,736)),memory_data['predictions'])
        self.assertEqual([x['predicted_block_B'] for x in forecast['cases']],
                         [x['conditional_96_block_B'] for x in memory_data['predictions'][:3]])
        scan=transfer.PUBLIC.parents[1]/'mem04/v1/storage.json'
        self.assertEqual(list(memory.reduce_scan(json.loads(scan.read_bytes()))),memory_data['guest_storage'])
