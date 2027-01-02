# SPDX-License-Identifier: GPL-3.0-or-later
import unittest

from .mixed import controls,trial,frontier,PLANS,END,M,schedule,run


class MixedTests(unittest.TestCase):
    def test_calendar(self):
        for mode,(width,delay) in PLANS.items():
            seq = list(schedule(0,4096,0,False,END,96*M,mode=mode))
            off = 0
            for marker,start,n in seq:
                self.assertEqual(start,off)
                self.assertLess(marker,END)
                if start>=384:
                    self.assertEqual(start-marker,128)
                if marker>=96*M:
                    self.assertEqual(n,128)
                self.assertLessEqual(n,width)
                off += n
            self.assertGreaterEqual(off,END)

    def test_physical(self):
        control = controls()
        self.assertEqual([x['grants'] for x in control['local']],[496,496])
        self.assertEqual(control['hot']['smb-final/encrypt'][2],32.5)

    def test_archived(self):
        old = run(queue=128,cpu=(6,6),bus=512)
        now = trial('B',2,128)
        for k in ('both','rates','p99_ms','first_ms','cpu_pct','bus_pct','jumps'):
            self.assertEqual(old[k],now[k])

    def test_asymmetric(self):
        a,b = trial('W',2,128,speed=40),trial('W',2,128,peer=40)
        self.assertLess(a['rates'][0],a['rates'][1])
        self.assertLess(b['rates'][1],b['rates'][0])

    def test_tradeoff(self):
        b,w = trial('B',2,128),trial('W',2,128)
        self.assertGreater(w['both'],b['both'])
        self.assertGreater(w['commands'],b['commands'])
        self.assertLess(w['span_KiB'],b['span_KiB'])
        self.assertLess(trial('W',2,0,delay_us=12000)['both'],
                        trial('B',2,0,delay_us=12000)['both'])
        self.assertEqual(frontier(dict(B=b,W=w,C=dict(b,commands=b['commands']+1))),['B','W'])
