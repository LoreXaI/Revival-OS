# SPDX-License-Identifier: GPL-3.0-or-later
import json
import unittest
from unittest.mock import patch

from . import f6_cal89 as cal, f6_factor as sim, f6_freeze89 as freeze
from .f5_84.freeze import pack, digest


class Calibration(unittest.TestCase):
    def test_partition(self):
        data = cal.derive()
        self.assertEqual(len(data['off']),10)
        self.assertEqual([r['index'] for r in data['on']],[2,6,7,11])
        self.assertIsNone(data['controls']['rx-single']['outer_irq']['amplitude'])
        self.assertTrue(all(x['derived_abs']<x['former_abs'] for x in data['in_session_checks']))
        self.assertEqual(cal.proxies(),(18,11,19))
        self.assertFalse(cal.sources()['score']['fit_allowed'])
        self.assertFalse(data['independent'])

    def test_timing_reject_overlap(self):
        with self.assertRaises(ValueError):
            cal.contention([[0,42,7,7]]*3364+[[42,1,0,0]]*11+[[44,1,5,5]])

    def test_shares(self):
        self.assertEqual(sim.frontier({'a':[1,1],'b':[1,1],'c':[2,2],'d':[0,2]}),['a','b','d'])
        self.assertEqual(len(list(sim.scenarios())),424)
        self.assertEqual(len(set(sim.scenarios())),424)
        self.assertEqual(digest(sim.f6_protocols.design_csv()),sim.MATRIX)

    def test_across_ports(self):
        cache = sim.Heads('benefit',0)
        cache.move('GE0','001',16,0)
        cache.move('GE1','010',0,16)
        self.assertEqual(cache.stats['GE0>GE1'],16)
        self.assertFalse(cache.q)
        cache.move('GE0','001',64,0)
        self.assertEqual(len(cache.q),32)
        cache.move('GE0','000',1,1)
        self.assertEqual(len(cache.q),32)

    def test_rearm(self):
        key = ((('NFSv3','tx'),('NFSv3','rx')),2,0,'neutral',0,True,0,18,True)
        a = sim.run(key,('000','000'))
        b = sim.run(key,('100','000'))
        self.assertEqual((a['ports']['GE0']['skips'],b['ports']['GE0']['skips'],
                          b['ports']['GE1']['skips']),(0,1,0))
        for name in a['ports']:
            self.assertEqual(a['ports'][name]['delivered_B'],b['ports'][name]['delivered_B'])

    def test_ledger(self):
        raw = pack(freeze.freeze())
        spec = json.loads(raw)['validation']
        before = dict(parents=['eth06-t0-85-val'],receipts=['c'*64],boots=['d'*64])
        history = pack(before)
        rows = [dict(id=k,status='complete',values={'irq':1234,'polls':1357},missing_reason={})
                for k in freeze.ORDER]
        block = dict(parent=freeze.MOTHER,boot_sha256='a'*64,receipt_sha256='b'*64,cases=rows)
        obs = dict(schema='eth06-t0-observations-v1',forecast_sha256=digest(raw),
                   freeze_commit='e'*40,profile_sha256=spec['profile_sha256'],sessions=[block])
        # Synthetic prior ledger only. The physical entry point pins the real one.
        with patch.object(freeze,'PREVIOUS',digest(history)):
            raw = pack(freeze.freeze())
            obs['forecast_sha256'] = digest(raw)
            def score(seen):
                return freeze.review(raw,digest(raw),'e'*40,obs,history,seen)
            result = score(before)
            self.assertEqual(len(result['pending']),2)
            for ledger in (result['seen'],dict(before,boots=[]),dict(before,receipts=[])):
                with self.assertRaises(ValueError):
                    score(ledger)
            for change in (dict(boot_sha256='d'*64),dict(receipt_sha256='c'*64),
                           dict(parent='eth06-t0-89-cal'),dict(cases=rows[::-1])):
                obs['sessions'] = [dict(block,**change)]
                with self.assertRaises(ValueError):
                    score(before)


class Ablation(unittest.TestCase):
    def test_interaction(self):
        from .f6_ablation import effects
        # N0 costs 5, T1 saves 2. R0 and T1 save a further 12 together.
        y = [5*bool(i&32)-2*bool(i&1)-12*bool(i&16)*bool(i&1) for i in range(64)]
        gap,keep,means,pairs,phi,high = effects(y)
        self.assertEqual((gap,high),(-9,0))
        self.assertEqual(keep,[5,-12,0,0,0,-14,5,-12,-14])
        self.assertEqual(phi,[300,-360,0,0,0,-480])
        self.assertEqual(means[5],-8*32)
        self.assertEqual(sum(pairs),-12*16)

    def test_three_way(self):
        from .f6_ablation import effects
        result = effects([6*int(i&7==7) for i in range(64)])
        self.assertEqual(result[-1],6)
        self.assertEqual(result[-2],[0,0,0,120,120,120])
        with self.assertRaises(ValueError):
            effects([0]*63)
