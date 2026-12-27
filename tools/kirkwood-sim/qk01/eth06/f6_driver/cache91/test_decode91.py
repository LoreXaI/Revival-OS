# SPDX-License-Identifier: GPL-3.0-or-later
import unittest
from decode91 import decode


def page(mode=4, rate=200000000, pair='1 0 0 0 0 1'):
    rows = [f'cache91-v1 2 7 3 {mode} {rate} 2000000 100',
            'reclaim 1'+' 0'*23, 'refill'+' 0'*24]
    for tag in ('tx','rx'):
        rows.append(tag+' 0'*11)
        for k in range(6):
            rows.append(f'{tag}-{k} '+(pair if k==5 and tag=='tx' else '0 0 0 0 0 0'))
        rows.extend(f'{tag}-w{k}'+' 0'*4 for k in (0,1))
    return ('\n'.join(rows)+'\n').encode()


class Decoder(unittest.TestCase):
    def test_zero_and_absent(self):
        for m in (4,5,6):
            r=decode(page(m),2,7,3,m)
            self.assertTrue(r['tx']['timing_usable'])
            self.assertFalse(r['rx']['timing_usable'])

    def test_bad_rate_and_timer(self):
        for raw in (page(rate=133000000),page(pair='0 0 0 0 1 0')):
            self.assertFalse(decode(raw,2,7,3,4)['tx']['timing_usable'])

    def test_reject(self):
        for raw in (page()+b'\n',page()[:-1],page(pair='0 0 0 0 0 0'),page(pair='1 8 1 2 0 0'),
                    page().replace(b'tx-w0 0',b'tx-w0 1'),page().replace(b'reclaim 1 0 0',b'reclaim 1 0 4')):
            with self.assertRaises(ValueError):
                decode(raw,2,7,3,4)
        for ids in ((1,7,3,4),(2,6,3,4),(2,7,4,4),(2,7,3,6)):
            with self.assertRaises(ValueError):
                decode(page(),*ids)
