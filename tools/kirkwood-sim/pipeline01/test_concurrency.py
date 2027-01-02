# SPDX-License-Identifier: GPL-3.0-or-later
import unittest

from read04.streams04b import run as historical
from .concurrency import run, need, evidence, occupy, PERIOD


class Concurrent(unittest.TestCase):
    def test_reference(self):
        for delay in (0,11,12,13):
            for ports in (1,2):
                cap = 76.5 if ports==2 else 110
                old = historical(delay_ms=delay,cap=(cap,cap),shared_link=ports==1)
                new = run(delay_us=delay*1000,rate=cap,ports=ports,extra=512)
                self.assertEqual(new['both'],old['both_MiB_s'])
                self.assertEqual(new['jumps'],old['jumps'])
                self.assertEqual(new['first_ms'],old['first_ms'])

    def test_first_completion(self):
        for t,member in ((11299.999,1),(11300,0),(12933.987,0),(12933.988,1)):
            row = run(extra=512,delay_us=t)
            self.assertEqual(row['issue_us_member'][1][0][1],member)

    def test_threshold(self):
        self.assertEqual(need(76.5),267.5968)
        self.assertEqual(need(110),384)
        self.assertEqual(need(8),0)
        low,high = [run(queue=q,step=4) for q in (264,268)]
        self.assertLess(low['both'],high['both'])
        self.assertEqual(low['disk_KiB'],high['disk_KiB'])
        self.assertEqual(high['peak_pending_KiB'],[272,272])

    def test_cpu_gate(self):
        rows = [run(extra=512,queue=128,delay_us=12000,cpu=(6,6),wait_cpu=x)
                for x in (False,True)]
        self.assertEqual([r['issue_us_member'][0][1][0] for r in rows],[11300,12050])
        self.assertEqual([r['jumps'][0] for r in rows],[0,5])
        self.assertEqual(occupy(0,PERIOD,PERIOD//10),PERIOD+PERIOD//5)

    def test_limits(self):
        for ports in (1,2):
            opts = dict(ports=ports,rate=110 if ports==1 else 76.5,queue=320)
            self.assertLess(run(**opts)['both'],110 if ports==1 else 153)
            self.assertLess(run(**opts,cpu=(12,12))['both'],1000/12)
            self.assertLess(run(**opts,bus=150)['both'],75)
        self.assertEqual(sum(run(same=True)['disk_KiB'])*2,sum(run()['disk_KiB']))
        self.assertLess(sum(run(extra=512,pressure=96)['disk_KiB']),sum(run(extra=512)['disk_KiB']))

    def test_provenance(self):
        self.assertEqual(evidence()['nfs']['nfs-1']['ticks'],629)

    def test_retirement(self):
        opts = dict(extra=512,queue=320,pressure=96)
        kept = run(**opts)
        drained = run(**opts,retire_queue=True)
        self.assertLess(drained['both'],kept['both'])
        self.assertEqual(drained['disk_KiB'],kept['disk_KiB'])
        self.assertEqual(drained['peak_pending_KiB'],kept['peak_pending_KiB'])
