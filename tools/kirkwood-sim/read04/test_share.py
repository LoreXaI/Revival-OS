# SPDX-License-Identifier: GPL-3.0-or-later
import unittest
from .front import START, END, grants, service
from .share import fixed, trial, group, heads, Idle, tx, two_files


class ShareTests(unittest.TestCase):
    def test_release(self):
        for l in (2048, 4096):
            for b in (100, 75, 50, 40):
                results = group(l, peer=b)
                for r in results.values():
                    self.assertEqual(sum(r['sectors']), 2*(END+r['unused_KiB']))
                    self.assertEqual(r['max_ahead_KiB'], 640+l)
                    self.assertEqual(r['unused_KiB'], results['one']['unused_KiB'])
                    self.assertLessEqual(r['data_both_ms'], r['pending_both_ms'])
                    self.assertEqual(r['first_ms'], results['one']['first_ms'])
                self.assertEqual(results['one'], trial(fixed(0), lead=l, peer=b))

    def test_no_drains_from_future(self):
        f = Idle(2048, True)
        def event(off, a, b, busy=False):
            return f(START+off, 0, 0, a, b, busy)
        self.assertEqual(event(0, True, False), 1)
        self.assertEqual(event(512, False, True), 1)
        self.assertEqual(event(2048, True, True), 1)
        self.assertEqual(event(4096, False, True), 0)
        self.assertEqual(event(6144, True, False, True), 0)

    def test_phase_and_no_holes(self):
        for l in (2048,4096):
            for floor in (0,512):
                for n in (1,2,3,4):
                    plan = sorted(heads(n, l, floor=floor))
                    offsets = set()
                    for m,p,w in plan:
                        self.assertTrue(0 <= m <= p and p+w-m <= l+640)
                        for x in range(p,p+w,64):
                            self.assertNotIn(x,offsets)
                            offsets.add(x)
                    self.assertTrue(set(range(0,END,64)) <= offsets)
                    for stop in (START-128, START, START+1984, END-128):
                        self.assertEqual(sorted(heads(n,l,stop,floor)), [r for r in plan if r[0]<stop])
        self.assertEqual(sorted(heads(1,4096,START-128)), grants(0,4096,0,False,START-128))

    def test_pair_controls(self):
        self.assertEqual(tx()['rates_MiB_s'], [152.898, 151.915])
        for cap,l,expected in [(90,2048,89.374),(110,2048,107.97),
                               (220,2048,121.659),(220,4096,145.145)]:
            self.assertEqual(service('rr',lead=l,cap=cap)['MiB_s'], expected)
        slow = two_files(40,110,512)
        self.assertAlmostEqual(slow['both_MiB_s'], 2*min(slow['per_reader_MiB_s']), delta=.002)

    def test_negative(self):
        x = group(4096, peer=40)
        self.assertLess(x['equal']['MiB_s'], x['one']['MiB_s'])
        self.assertGreater(x['idle']['rest_p99_MiB_ms'], x['one']['rest_p99_MiB_ms'])
        before = trial(None, lead=4096, competitor=True)
        guarded = trial(Idle(4096,True), lead=4096, competitor=True)
        self.assertGreaterEqual(guarded['other_max_ms'], before['other_max_ms'])
