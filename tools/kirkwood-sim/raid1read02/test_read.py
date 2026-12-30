"""Negative controls use only the public replay."""
import json
from pathlib import Path
import unittest
from . import reduce as r
E=Path(__file__).resolve().parents[3]/'wiki/docs/testing/evidence/raid1-read-02/v1'


class ReadTest(unittest.TestCase):
    def setUp(self):
        self.raw=json.loads((E/'guest.json').read_bytes())['observed']

    def test_exact(self):
        self.assertEqual(r.replay(self.raw),json.loads((E/'report.json').read_bytes()))

    def test_lost(self):
        self.raw['up']['rows'].remove('RA-RESTORED 128')
        with self.assertRaises(ValueError):
            r.replay(self.raw)

    def test_bad_callback(self):
        rows=self.raw['down']['rows']
        i=next(i for i,s in enumerate(rows) if s.startswith('DISK 0 '))
        rows[i]='DISK 0 2 1 1 32 1 2'
        with self.assertRaises(ValueError):
            r.replay(self.raw)

    def test_no_promotion_from_hints(self):
        rows=r.decode('hints',self.raw['hints'])
        a=rows['keep:512:1:4096']
        b=rows['again:512:1:4096']
        self.assertEqual(a['fd_pages'],b['fd_pages'])
        self.assertGreater(a['max_pages'],b['max_pages'])
        self.assertFalse(rows['warm:128:1:4096']['sectors'])

    def test_mismatch(self):
        self.raw['live']['rows'].remove('PID PASS EBADF REUSE')
        with self.assertRaises(ValueError):
            r.replay(self.raw)

    def test_dynamic(self):
        rows=self.raw['volume']['rows']
        i=rows.index('PROFILE live')
        j=next(idx for idx,l in enumerate(rows) if idx>rows.index('PHASE 1',i) and l.startswith('GROW '))
        rows[j]=rows[j].replace('30002','30001')
        with self.assertRaises(ValueError):
            r.replay(self.raw)

    def test_caps(self):
        for name in ['volume','restricted']:
            p=r.decode(name,self.raw[name])
            def windows(seq):
                return [z['max_pages'] for z in p[seq]['windows']]
            self.assertEqual(windows('bound'),[32,256,64,256,1,256])
            self.assertEqual(windows('eio'),[32,256,64,16,1,16])
            self.assertEqual(windows('pause'),[1,256,1])
            self.assertEqual(windows('trim'),[32,256,32])
            self.assertEqual(windows('nfs20128')[-1],32)
