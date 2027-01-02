# SPDX-License-Identifier: GPL-3.0-or-later
import unittest

from .front import END, M, START, service
from .opportunity import calendar, rearm, trial, withdraw


class Opportunity(unittest.TestCase):
    def test_delivery(self):
        ref = trial(0,cap=110)
        storage = trial(384,cap=110)
        pipe = trial(0,cap=110,queue_kib=384)
        self.assertEqual([r['MiB_s'] for r in (ref,storage,pipe)],[60.337,98.092,98.279])
        self.assertEqual(ref['sectors'],pipe['sectors'])
        self.assertEqual(ref['commands'],pipe['commands'])
        self.assertEqual(storage['unused_KiB']-ref['unused_KiB'],512)
        self.assertEqual(trial(0),trial(0,queue_kib=384))
        self.assertGreaterEqual(pipe['total_ms'],264000/110)
        self.assertEqual(service('native',cap=110,queue_kib=384),pipe)

    def test_rearm(self):
        for lead in (0,384,4096):
            for prefix in range(0,513,128):
                items = list(rearm(lead,prefix))
                cut = START+80*M+prefix
                self.assertIn((cut,cut,128),items)
                self.assertIn((cut+START-128,cut+START,512),items)
                self.conserved(items)

    def conserved(self, items):
        cursor = last = 0
        for marker,offset,width in items:
            self.assertLessEqual(last,marker)
            self.assertLessEqual(marker,offset)
            self.assertEqual(offset,cursor)
            last,cursor = marker,offset+width
        self.assertGreaterEqual(cursor,END)

    def test_withdrawal(self):
        for gradual in (0,1):
            for cut in (96*M,96*M+512,99*M,100*M):
                items = list(calendar(4096,cut,gradual))
                self.conserved(items)
                ahead = [o+w-m for m,o,w in items if m>=cut]
                self.assertEqual(ahead,sorted(ahead,reverse=True))
                self.assertEqual(ahead[-1],640)
        self.assertEqual(withdraw(4096,96*M,'stay',100,40)['MiB_s'],50.979)
        self.assertGreater(withdraw(4096,96*M,'keep',100,40,True)['MiB_s'],95)
        self.assertLess(withdraw(4096,99*M,'keep',100,40,True)['MiB_s'],52)
        self.assertLess(withdraw(4096,96*M,'anchor',40,100)['MiB_s'],50)
        self.assertGreater(withdraw(4096,96*M,'dominant',40,100)['MiB_s'],90)

    def test_history_can_mislead(self):
        early = withdraw(4096,17*M,'dominant',100,40)
        self.assertEqual(early['precut_KiB'],[0,1536])
        self.assertLess(early['MiB_s'],42)
        self.assertGreater(withdraw(4096,96*M,'dominant',100,40)['MiB_s'],96)

    def test_eligible_geometry(self):
        for lead in (0,512,1024,2048,4096):
            single = trial(lead)
            pair = trial(lead,4096)
            self.assertEqual(sum(single['sectors']),sum(pair['sectors']))
            self.assertEqual(single['unused_KiB'],pair['unused_KiB'])
        self.assertLess(trial(1280,2048)['MiB_s'],1.05*trial(1280)['MiB_s'])
        self.assertGreater(trial(1408,2048)['MiB_s'],1.05*trial(1408)['MiB_s'])

    def test_idle_only_on_reuse(self):
        a = trial(4096,4096,cap=110)
        b = trial(4096,4096,cap=110,delay1=400)
        self.assertEqual(round(b['total_ms']-a['total_ms'],3),400)
        self.assertEqual(trial(4096,delay1=400),trial(4096))
        self.assertEqual(trial(4096,idle_cost=(25,400))['idle_events'],[0,0])
        self.assertGreater(trial(4096,competitor=True,idle_cost=(100,400))['idle_events'][1],0)
