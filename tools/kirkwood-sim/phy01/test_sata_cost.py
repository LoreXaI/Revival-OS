# SPDX-License-Identifier: GPL-3.0-or-later
"""Counterexamples and limits for the simulated SATA interrupt handler."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import unittest

from .resume import HISTORY
from .sata_cost.interpret import analyze, delay, distance, fit, service
from .sata_cost.measure import paths


def evidence(name):
    return json.loads((HISTORY / 'sata-v1' / (name + '.json')).read_text())


class TestCosts(unittest.TestCase):
    def test_intervals(self):
        for a,b,expected in [((0,40),(25,65),(0,65)), ((100,120),(0,20),(80,120)),
                             ((0,100),(30,40),(0,70)), ((1,1),(51,51),(50,50))]:
            self.assertEqual(distance(a,b),expected)
            self.assertEqual(distance(b,a),expected)
        for invalid in [(-1,5),(2,1),(0,)]:
            with self.assertRaises(ValueError):
                distance((0,1),invalid)

    def test_projection(self):
        arm = evidence('arm')
        for name,pin in arm['fixture_sha256'].items():
            data = (Path(__file__).parent / 'sata_cost' / name).read_bytes()
            self.assertEqual(sha256(data).hexdigest(),pin)
        out = analyze(arm,evidence('comparison'))
        self.assertEqual(out,evidence('cost'))
        self.assertEqual(out['nominal_cycles_at_1600MHz'],52826)
        self.assertEqual(out['reference_steps']['nonempty_handler'],235)
        self.assertEqual(arm['two_ports_saved']['reference']['mmio_r'],2)
        self.assertEqual(arm['two_ports_saved']['reference']['mmio_w'],1)

    def test_no_hidden_measurements(self):
        cases = evidence('arm')['cases']
        for k, row in cases.items():
            n = sum(map(int,k.split('+')))
            for mode in ('reference','irq_off','events_off'):
                self.assertEqual((row[mode]['mock_stamps'],row[mode]['record_bytes']),(0,0))
            for mode,extra in [('irq',0),('irq_tags',n)]:
                self.assertEqual(row[mode]['record_bytes'],64 + 16*extra)
                self.assertEqual(row[mode]['mock_stamps'],2 + 2*extra)
        for mode, metric in [('reference','arm_steps'),('irq','mmio_r'),('irq_tags','mmio_w')]:
            changed = deepcopy(cases)
            changed['4+4'][mode][metric] += 1
            with self.assertRaises(ValueError):
                fit(changed)

    def test_truncated_and_different_paths(self):
        def trace(seq):
            return ''.join(f'Trace 0: a [0/{x}/0/0]\n' for x in seq)
        self.assertEqual(paths(trace('123123'),1,3),[1,2])
        for bad in ['123','12312','123143','1231233','1123']:
            with self.assertRaises(ValueError):
                paths(trace(bad),1,3)

    def test_wait_is_not_throughput(self):
        self.assertEqual(delay(4,5,[(9,3)]),5)
        self.assertEqual(delay(9,5,[(9,3)]),8)
        short,long = [service(5,10,0,n) for n in (4,500)]
        self.assertEqual(short['saved_pp'],long['saved_pp'])
        self.assertGreater(short['B']['max_us'],short['A']['max_us'])
        self.assertLess(long['B']['max_us'],long['A']['max_us'])
        with self.assertRaises(ValueError):
            service(15,10,0,500)
