# SPDX-License-Identifier: GPL-3.0-or-later
import unittest

from .front import service, START
from .native_matrix import run, LEADS, Sequential
from .share import Idle


class TestSelectors(unittest.TestCase):
    def test_inherit(self):
        for mode in ('native','next'):
            self.assert_metrics(run(mode,0), service(mode))
        for lead in LEADS:
            self.assert_metrics(run('native',lead), service('one',lead=lead))

    def assert_metrics(self, r, reference):
        self.assertEqual({k:r[k] for k in reference},reference)

    def test_idle_compatible(self):
        for lead in LEADS:
            group = max(lead,512)
            for args in ({}, dict(peer=40), dict(competitor=True), dict(pressure_at=96*1024)):
                selections = []
                ref = run('idle',lead,record=selections,**args)
                self.assert_metrics(run('edge',lead,group,**args), ref)
                for phase in (0,128,2048):
                    for mode in ('relative','wide'):
                        observed = []
                        self.assert_metrics(run(mode,lead,group,mode=='wide',observed,phase=phase,**args),ref)
                        self.assertEqual(observed,selections)

    def test_idle_divergence(self):
        # Both free at a group boundary, only previous member busy on the next BIO.
        # Keep revisits the choice one BIO too soon. Relative stays inside the group.
        for mode,want in [('next',1),('keep',0),('relative',0)]:
            p = Sequential(mode,4096)
            self.assertEqual(p(START,0,0,False,False,False),want)
            self.assertEqual(p.ff,want)
            if mode != 'next':
                self.assertEqual(p(START+512,0,0,True,False,False),int(mode=='keep'))
        p = Idle(4096)
        self.assertEqual(p(START,0,0,False,False,False),0)
        self.assertEqual(p(START+512,0,0,True,False,False),0)

    def test_failfast(self):
        p = Sequential('keep',4096)
        self.assertEqual(p(START,0,0,True,True,False),0)
        self.assertEqual(p.extra,1)
        p = Sequential('native',0,True)
        self.assertEqual(p(0,0,0,False,False,False),0)
        self.assertEqual((p.ff,p.extra),(1,0))
        self.assertEqual(p(128,0,0,True,False,False),0)
        self.assertEqual((p.ff,p.extra),(1,0))

    def test_negative(self):
        for short in (16*1024,16*1024+192,START-128):
            native = run('native',4096,stop=short)
            self.assertGreater(run('relative',4096,4096,True,stop=short)['total_ms'],native['total_ms'])
            wide = run('wide',4096,4096,True,stop=short)
            self.assertEqual(wide['total_ms'],native['total_ms'])
            self.assertEqual(wide['commands'][1],0)
        self.assertNotEqual(run('edge',4096,phase=128,peer=40)['commands'],
                            run('relative',4096,phase=128,peer=40)['commands'])
        self.assertGreater(run('relative',4096,peer=40,competitor=True)['other_max_ms'],
                           run('native',4096,peer=40,competitor=True)['other_max_ms'])
