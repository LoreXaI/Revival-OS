# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic pages only. Clock data exercise arithmetic, never calibrate hardware."""
from hashlib import sha256
import unittest

from . import f6_cost92 as cost
from .f6_driver.cache91.decode91 import BASE, EXTRA, TIMES


def sample(gen, patch=False, ops=32, mode=2, empty=140, side='rx', mixed=False,
           phase='fixture', concurrent=False, rate=200000000, block=None, pin=None):
    bit = 2 if side == 'rx' else 1
    profile = bit if patch else 0
    base = dict.fromkeys(BASE, 0)
    extra = dict.fromkeys(EXTRA, 0)
    work = [0]*4
    base['valid'] = 32 if mode == 2 else 1
    if mode == 2:
        if side == 'rx':
            extra['pages'] = work[2] = ops
            if patch:
                base['pre'] = base['gets'] = work[0] = ops
            if mixed:
                extra['roll'] = 1
        else:
            extra['tx_napi' if patch else 'tx_stock'] = work[3] = ops
            if patch:
                base['post'] = base['puts'] = work[1] = ops
    if mode == 3:
        if side == 'rx':
            base.update(batches=1, heads=16, gets=1, post=15, with_bulk=1)
            extra.update(pages=1, roll=1)
        else:
            base.update(puts=1, pre=63, post=32, flushes=1, with_flush=1)
            extra.update(tx_napi=1)
    rows = [f'cache91-v1 2 {profile} {gen} {mode} 200000000 2000000 100']

    def line(key, values):
        rows.append(' '.join(map(str, [key, *values])))

    for tag in ('reclaim', 'refill'):
        line(tag, base.values() if tag.startswith('rec' if side=='tx' else 'ref') else [0]*len(BASE))
    for tag in ('tx', 'rx'):
        line(tag, extra.values() if tag == side else [0]*len(EXTRA))
        bins = {}
        if tag == side:
            if mode == 2:
                price = 300 - (65 if side=='rx' else 45)*int(patch)
                ticks = (price*ops+2*empty)//5
                bins['special' if mixed else 'plain'] = [2,ticks,ticks//2,(ticks+1)//2,0,0]
            elif mode == 3:
                for k in (('alloc','boundary') if side=='rx' else ('drain',)):
                    bins[k] = [1,20,20,20,0,0]
            elif mode >= 4:
                val = empty//5 if mode == 4 else empty
                bins['pair'] = [1,val,val,val,0,int(val==0)]
        for j,k in enumerate(TIMES):
            line(f'{tag}-{j}', bins.get(k, [0]*6))
        for j in (0,1):
            line(f'{tag}-w{j}', work if tag==side and j==mixed else [0]*4)
    raw = ('\n'.join(rows)+'\n').encode()
    return cost.observation(raw, pin=pin or sha256(raw).hexdigest(), phase=phase, boot='example',
                            port=0, index=2, profiles=[f'{profile:03b}','000'], generation=gen,
                            mode=mode, direction=side, scenario='controlled', concurrent=concurrent,
                            block=block or str((gen+1)//2), orion_hz=rate)


def example():
    a,b = sample(1), sample(2, True)
    changed = sample(2, True, empty=300)
    refs = [sample(7,mode=4), sample(9,mode=4)]
    higher = [sample(8,True,mode=4,empty=300), sample(10,True,mode=4,empty=300)]
    co = [sample(2*j+1, ops=n, empty=140+5*n) for j,n in enumerate((8,16,32))]
    controls = [sample(2*j+2,mode=4,empty=140+5*n) for j,n in enumerate((8,16,32))]
    return dict(origin='synthetic', fit_allowed=False, equal=cost.paired(a,b),
                correlated=cost.regression(co,refs=controls),
                tx=cost.paired(sample(1,side='tx'),sample(2,True,side='tx')),
                unequal=cost.paired(a,changed,stock_refs=refs,variant_refs=higher),
                stock=cost.regression([a,sample(3,ops=8),sample(5,ops=16)],refs=refs),
                variant=cost.regression([b,sample(4,True,8),sample(6,True,16)]))


class Contrast(unittest.TestCase):
    def test_equal_and_unequal(self):
        r = example()
        self.assertEqual(r['equal']['saving_ns_per_op'],65)
        self.assertEqual(r['unequal']['saving_ns_per_op'],55)
        self.assertEqual(r['unequal']['adjusted_range_ns_per_op'],[65,65])
        self.assertAlmostEqual(r['stock']['line']['intercept_minus_empty_ns'],0)
        self.assertEqual(r['stock']['line']['marginal_ns_per_op'],300)
        self.assertAlmostEqual(r['variant']['line']['marginal_ns_per_op'],235)
        self.assertEqual(cost.paired(sample(1,side='tx'),sample(2,True,side='tx'))
                         ['saving_ns_per_op'],45)

    def test_events_are_distinct(self):
        for side, keys in [('rx',{'alloc','boundary'}),('tx',{'drain'})]:
            r = cost.subtract(sample(1,True,mode=3,side=side),
                              [sample(2,True,mode=4,side=side)])
            self.assertEqual(set(r['intervals']),keys)
            for x in r['intervals'].values():
                self.assertEqual(x['adjusted_ns'],-40)
        a,b = sample(1,mixed=True),sample(2,True,mixed=True)
        self.assertFalse(cost.paired(a,b)['available'])
        self.assertTrue(cost.paired(a,b,'special')['mixed_events'])

    def test_stability(self):
        for mode in (4,5,6):
            r=cost.controls([sample(1,mode=mode,empty=0),sample(2,mode=mode)])
            self.assertEqual((r['zeros'],r['spread_ns']),(1,140))
        self.assertIsNone(cost.controls([sample(1,mode=4)])['spread_ns'])
        self.assertIsNone(cost.regression([sample(i) for i in (1,3,5)])['line'])
        self.assertFalse(cost.paired(sample(1),sample(2,True,8))['available'])

    def test_empty_cost_covaries_with_work(self):
        rows, refs = [], []
        for j, n in enumerate((8,16,32)):
            rows.append(sample(2*j+1, ops=n, empty=140+5*n))
            refs.append(sample(2*j+2, mode=4, empty=140+5*n))
        report=cost.regression(rows,refs=refs)
        self.assertAlmostEqual(report['line']['marginal_ns_per_op'],310)
        self.assertAlmostEqual(report['block_adjusted']['marginal_ns_per_op'],300)
        self.assertNotIn('block_adjusted',cost.regression(rows,refs=refs[:2]))

    def test_refusals(self):
        for args in (dict(phase='validation'), dict(pin='x')):
            with self.assertRaises(ValueError):
                sample(1,**args)
        for args in (dict(concurrent=True),dict(rate=None),dict(block='x'),dict(side='tx')):
            with self.assertRaises(ValueError):
                cost.paired(sample(1),sample(2,True,**args))
        for mode in (5,6):
            with self.assertRaises(ValueError):
                cost.subtract(sample(1),[sample(2,mode=mode)])
        with self.assertRaises(ValueError):
            cost.regression([sample(1),sample(1)])
        with self.assertRaises(ValueError):
            cost.controls([sample(1,mode=4),sample(2,mode=5)])


if __name__ == '__main__':
    import json
    print(json.dumps(example(), indent=2, sort_keys=True))
