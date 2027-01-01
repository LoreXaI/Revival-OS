"""Archived geometry with separately identified synthetic control snapshots."""
from copy import deepcopy
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
import struct
import unittest

from dataset import decode
from diagv3.observations import render
from txreclaim01.observed.reduce import git
from .reducer import (CAND, BASE, NOTES, P1, OFFSET, MIB, CONTROL, ORDER,
                      reduce_lot, unpack, status, measure)
from .sizing import forecast, cb128


@lru_cache(maxsize=4)
def archived(profile):
    series = 'nfs' if profile in ('single','tandem') else 'local'
    return decode(git(CAND,BASE+series+'-v1/'+profile+'.json',{}))['rows']


def example(profile='local', md=True):
    """Synthetic test only. Clones old timing for negative controls."""
    source = archived(profile if profile!='stop16plus192' else 'stop16x64')
    items = []
    off = [3,0,131,0,0,5,0,0]   # stale, allowed before arm
    for i,arm in enumerate(CONTROL if md else ORDER):
        trial = arm.startswith('GROW')
        row = deepcopy(source[3 if arm.startswith('MD') else 0])
        armed = [3,3,0,0,0,0,0,0] if trial else off
        end = [3,3,131,0,0,2,0,0] if trial else off
        if trial and profile!='stop16x64':
            end[3:5] = [1, OFFSET//4096 + 4128]
        done = [3,0,*end[2:]]
        if profile=='stop16plus192':
            extra = 192*1024
            r = row['reader']
            r.update(dose_B=r['dose_B']+extra,bytes_B=r['bytes_B']+extra,
                     tail_B=extra,tail_ns=1,last_ns=r['last_ns']+1)
            row['edge_uncertainty_ns'] -= 1
            for key in ('end','stable','drain'):
                for dev in ('rd0','parent0','md0'):
                    row[key]['disk'][dev][2] += extra//512
        items.append(dict(arm=arm,row=row,md_after_kib=128,disarmed=True,drained=True,
                          integrity=True,exclusive=True,tx=[[0,0,0],[0,0,1],[0,0,0]],
                          receipt=sha256(('fixture-%s'%i).encode()).hexdigest(),
                          boot='a'*64,inode='b'*64,inode_after='b'*64,target='b'*64,
                          second_inode='c'*64,offset_B=OFFSET,size_B=5120*MIB,
                          ra=[off,armed,end,done,done]))
    return dict(p1=P1,notes=NOTES,profile=profile,doses=items)


class Final(unittest.TestCase):
    def test_freeze(self):
        self.assertEqual(render(forecast()),Path(__file__).with_name('forecast.json').read_bytes())
        self.assertTrue(all(not r['signal_above_floor'] for r in forecast()['guard']))
        self.assertFalse(forecast(2,5)['tmpfs']['signal_above_floor'])
        self.assertTrue(forecast()['tmpfs']['signal_above_floor'])
        self.assertEqual(forecast(3)['tmpfs']['equivalent_first_writes_needed'],8)
        self.assertIsNone(cb128(3,0,2)['minimum_integer_net_ns_per_copy'])
        self.assertEqual(cb128(2,2,0)['minimum_integer_net_ns_per_copy'],10000001)
        with self.assertRaises(ValueError):
            cb128(1,2,0)

    def test_binary(self):
        ok = struct.pack('<8I',3,3,170,40,4128,2,0,0)
        self.assertEqual(unpack(ok)['first'],4128)
        for bad in (ok[1:],ok+b'0',ok[::-1],[3,3,0,40,4128,0,0,0],[3,3,1,1,0,0,0,0]):
            with self.assertRaises(ValueError):
                unpack(bad)

    def test_archived_real_controls(self):
        for profile in ('local','stop16x64','single','tandem'):
            for row in archived(profile):
                cap = row.get('md_KiB',row.get('ra_before'))
                if cap in (128,512):
                    metrics,_,facts = measure(profile,row,cap)
                    self.assertGreater(metrics['MiB_s'],0)
                    self.assertIn('rd0',facts['members']['members'])
                    if profile=='tandem':
                        self.assertGreater(facts['combined_MiB_s'],0)

    def test_cut(self):
        short = reduce_lot(example('stop16x64'))
        self.assertEqual(short['finding'],'negative_control')
        extra = reduce_lot(example('stop16plus192'))
        self.assertEqual(extra['rows'][3]['ra']['first_relative_page'],4128)
        self.assertEqual(extra['rows'][3]['metrics']['extra_sectors'],384)
        self.assertEqual(extra['primary'],'extra_sectors')
        bad = example('stop16plus192')
        bad['doses'][0]['row']['reader']['tail_ns'] = 0
        with self.assertRaises(ValueError):
            reduce_lot(bad)

    def test_failure(self):
        for key,bad in [('md_after_kib',512),('tx',[[0,0,0]]*3),('inode_after','d'*64),
                        ('offset_B',0),('exclusive',False),('drained',False),('integrity',False)]:
            data = example()
            data['doses'][3][key]=bad
            with self.assertRaises(ValueError):
                reduce_lot(data)
        for i,k,val in [(1,2,1),(2,6,1),(3,1,3),(4,2,500)]:
            item = example()['doses'][3]
            item['ra'][i][k]=val
            with self.assertRaises(ValueError):
                status(item,True)

    def test_missed_grants_and_concurrency(self):
        data = example('single',False)
        self.assertEqual(reduce_lot(data)['finding'],'no_repeated_throughput_signal')
        for s in data['doses'][3]['ra'][2:]:
            s[3:5]=[0,0]
        self.assertEqual(reduce_lot(data)['finding'],'not_exercised_in_both_orders')
        data = example('tandem')
        item = data['doses'][3]
        for s in item['ra'][2:]:
            s[7]=1
        self.assertEqual(reduce_lot(data)['finding'],'attribution_uncertain')
        item['second_inode']=item['inode']
        with self.assertRaises(ValueError):
            reduce_lot(data)

    def test_mixed_or_replayed_receipts(self):
        for key in ('receipt','boot','arm'):
            d=example()
            d['doses'][1][key] = 'f'*64 if key=='boot' else d['doses'][0][key]
            with self.assertRaises(ValueError):
                reduce_lot(d)
