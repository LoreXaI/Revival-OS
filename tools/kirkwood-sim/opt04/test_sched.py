# SPDX-License-Identifier: GPL-2.0
"""Six synthetic states, coactivity and optional replay of three pinned receipts."""
import json
import subprocess
import unittest

from . import sched


class Model(unittest.TestCase):
    def state(self, **delta):
        args = dict(power='spinning', power_age_s=20, host=False, internal=False, raid=False)
        return sched.classify(**(args | delta))

    def test_six_states(self):
        for state, flags in [('unknown',dict(internal=None)), ('quiet',{}),
                             ('standby',dict(power='standby')), ('internal',dict(internal=True)),
                             ('host',dict(host=True)), ('raid',dict(raid=True))]:
            self.assertEqual(self.state(**flags)['state'],state)
        self.assertEqual(self.state(power='unknown')['state'],'unknown')
        self.assertEqual(self.state(power='standby',power_age_s=76)['state'],'unknown')
        with self.assertRaises(ValueError):
            self.state(raid='false')

    def test_empty_queue(self):
        q = dict(in_flight=0)
        self.assertIsNone(sched.member_history(q,1))
        q.update(queue_milli=0,busy_pct=0)
        self.assertIsNone(sched.member_history(q,361))
        self.assertTrue(sched.member_history(q|dict(busy_pct=1),10))
        self.assertFalse(sched.member_history(q,10))
        for flag in ('internal','raid'):
            self.assertEqual(self.state(host=sched.member_history(q,10),**{flag:True})['state'],flag)

    def test_joint_signals(self):
        active=self.state(host=True,internal=True,raid=True)
        self.assertEqual(active['state'],'raid')
        self.assertEqual(active['active'],['raid','internal','host'])
        self.assertIn('standby_with_activity',self.state(power='standby',host=True)['uncertain'])
        self.assertEqual(self.state(internal=True,raid=None)['uncertain'],['raid'])

    def test_union(self):
        signals=[('host',0,10),('host',1,3),('internal',5,15),('raid',8,12)]
        self.assertEqual(sched.overlap(signals),dict(
            by_signal=dict(host=10,internal=10,raid=4),union=15,at_least_two=7,all_three=2))
        self.assertEqual(sched.overlap([('raid',0,1),('internal',1,3)])['at_least_two'],0)
        with self.assertRaises(ValueError):
            sched.overlap([('internal',3,2)])

    def test_unknown_cost(self):
        counts=dict.fromkeys(sched.COUNTS,0)
        ticks=dict.fromkeys(sched.TICKS,0)
        self.assertIsNone(sched.health(1,ticks,counts)['smart_cpu_ms_per_attempt'])
        with self.assertRaises(ValueError):
            sched.health(1,ticks,counts|dict(power_probes=-1))
        with self.assertRaises(ValueError):
            sched.replay(b'{}')


class PublicReplay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if subprocess.call(['git','cat-file','-e',sched.REV],cwd=sched.HERE,stderr=subprocess.DEVNULL):
            raise unittest.SkipTest('missing candidate object, use opt04.sched --input')
        raw=sched.archived()
        cls.source=json.loads(raw)
        cls.result=sched.replay(raw)

    def test_roles(self):
        self.assertIsNone(self.result['continuous_overlap_s'])
        self.assertEqual(len(self.result['observations']),3)
        for e in self.result['observations']:
            self.assertEqual(e['host_signal'],'quiet')
            self.assertEqual([m['state'] for m in e['members']],['internal','standby'])
            self.assertTrue(all(m['host_history'] is False for m in e['members']))

    def test_accounting(self):
        windows=self.result['windows']
        self.assertEqual([w['health_cpu_ms'] for w in windows],[11300,10220])
        self.assertEqual([w['host_io'] for w in windows],[[False,False]]*2)
        r=self.result['pooled']
        self.assertEqual((r['elapsed_s'],r['health_span_s']),(614.13,615))
        self.assertEqual(r['health_cpu_pct'],3.499187)
        self.assertEqual(r['power_cpu_ms_per_probe'],188.684)
        self.assertIsNone(r['smart_cpu_ms_per_attempt'])
        self.assertEqual(r['global_births'],7956)

    def test_reject_restart(self):
        left,right=self.source['edges'][:2]
        for delta in [dict(scheduled_role=1),dict(health_s=left['health_s']),dict(system_processes=0)]:
            with self.assertRaises(ValueError):
                sched.interval(left,right|delta,self.source['windows'][0])
