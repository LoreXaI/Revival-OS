# SPDX-License-Identifier: GPL-3.0-or-later
import unittest

from .physical92 import MIB, ORDER, chunks, compare


class Paired(unittest.TestCase):
    def test_equal_offsets(self):
        big = chunks(8*MIB, [8, 16, 24, 32, 40, 48, 49])
        self.assertEqual(big, chunks(MIB, list(range(1,50))))
        self.assertEqual(big, dict(full_ns=[8]*6, tail_ns=1))
        with self.assertRaises(ValueError):
            chunks(MIB, list(range(1,49)))

    def test_alias(self):
        rows = [dict(id=name, slot=slot, cap_B=k*MIB, window_B=k*MIB, peak_reads=1,
                     trace_sha256=name, first_ns=i, max_gap_ns=i, max_between_ns=i,
                     MiB_s=1, minima={'1':None,'5':None}, worker={'worker_ms':1},
                     system_wider={'busy_ns':1}, tcp={'nas':{'total_retrans':0}})
                for i,(name,slot,k) in enumerate(zip(['a8','b1-r3','b2','a2'], ORDER, [8,1,1,8]))]
        self.assertEqual([x['first_ns'] for x in compare(rows)], [1,-1])
        self.assertEqual(rows[1]['id'], 'b1-r3')
        for bad in [rows[:3], rows[::-1], rows[:2]+[dict(rows[2],trace_sha256='b1-r3')]+rows[3:]]:
            with self.assertRaises(ValueError):
                compare(bad)

    def test_proxy(self):
        from .physical92 import proxy_times
        frames = [[0,'plain',180,1,2], [184,'transform',MIB+80,120,190]]
        p = dict(max_depth=1,lengths=[MIB],submit=[5],recv=[95],sink=[100])
        self.assertEqual(proxy_times(p,frames,100), dict(submit_to_header_ns=[15],
                         header_to_drain_ns=[70],drain_to_recv_ns=[5]))
        for wrong in [dict(max_depth=2),dict(lengths=[MIB*8]),dict(submit=[25])]:
            with self.assertRaises(ValueError):
                proxy_times(dict(p,**wrong),frames,100)
