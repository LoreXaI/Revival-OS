# SPDX-License-Identifier: GPL-3.0-or-later
import json
import unittest
from .front import service, suite, grants, START, M, END
from .measured import ROOT, load, budgets, Clock


class ModelTests(unittest.TestCase):
    def test_public_replay(self):
        self.assertEqual(suite(), json.loads((ROOT/'front.json').read_bytes()))

    def test_clocks(self):
        traces = load()
        self.assertEqual(sum(len(x['step_ns']) for x in traces), 3696)
        for t in traces:
            clock = Clock(t)
            c = t['counters']
            self.assertEqual(clock.at(END), c['elapsed_ns'])
            self.assertEqual(clock.at(M), round(c['first_ms']*10**6))
            for i, key in ((131,'p50_ms'),(249,'p95_ms'),(260,'p99_ms'),(262,'p100_ms')):
                self.assertEqual(sorted(t['step_ns'][1:])[i]/1e6,c[key])
            if t['profile']=='GROW512':
                for lead in (0,1024,2048):
                    ref = service('one',lead=lead,clock=clock,startup=0)
                    self.assertEqual(ref['total_ms'],round(c['elapsed_ns']/1e6,4))
                    self.assertEqual(ref['first_ms'],round(c['first_ms'],4))
        spans = [x for x in budgets(traces) if x['profile']=='GROW512']
        self.assertEqual([[r[k]['cover_10ms'] for k in ('1','2')] for r in spans],
                         [[41,60],[47,60]])

    def test_grants_and_no_clairvoyance(self):
        for lead in (0,512,1024,2048,4096):
            rows = grants(lead,4096,0,False,END)
            self.assertEqual(rows[131],(START-128,START,512))
            self.assertEqual([x[1] for x in rows],sorted(x[1] for x in rows))
            for stop in (START-128, START-64, 32*M+64):
                self.assertEqual([x for x in rows if x[0]<stop],grants(lead,4096,0,False,stop))
            a,b = (service(k,lead=lead) for k in ('one','rr'))
            self.assertEqual(a['unused_KiB'],384+lead)
            for k in ('max_ahead_KiB','first_ms','unused_KiB'):
                self.assertEqual(a[k],b[k])
            self.assertEqual(sum(a['sectors']),sum(b['sectors']))
        self.assertEqual(service()['commands'],[627,0])

    def test_no_preseek_shortcut(self):
        a,b = service(),service('perfect_seek')
        self.assertEqual(a['total_ms'],b['total_ms'])
        self.assertEqual(b['data_both_ms'],0)
        self.assertGreater(b['positioning_hidden_ms'],600)
        self.assertGreater(service('perfect_seek',unit=128)['data_both_ms'],0)
        self.assertLess(service('split',seek=2)['total_ms'],a['total_ms'])
        self.assertGreater(service('split',seek=5)['total_ms'],a['total_ms'])

    def test_cost_moves(self):
        one = service('one',lead=2048,competitor=True)
        rr = service('rr',lead=2048,competitor=True)
        self.assertLess(rr['total_ms'],one['total_ms'])
        self.assertGreater(rr['other_max_ms'],one['other_max_ms'])
        self.assertGreater(service('rr',lead=2048,peer=40)['total_ms'],one['total_ms'])
        self.assertEqual(service('rr',lead=2048,pressure_at=96*M)['unused_KiB'],384)
