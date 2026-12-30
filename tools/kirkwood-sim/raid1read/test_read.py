"""Falsification controls for the filtered replay."""
from pathlib import Path
import json
import unittest

from . import reduce as r

E=Path(__file__).resolve().parents[3]/'wiki/docs/testing/evidence/raid1-read-01/v1'


class ReadTest(unittest.TestCase):
    def setUp(self):
        self.raw=json.loads((E/'observations.json').read_bytes())

    def test_public(self):
        self.assertEqual(r.reduce_all(self.raw),json.loads((E/'results.json').read_bytes()))

    def test_missing_shutdown(self):
        self.raw['base']['records'].remove('RA-RESTORED 128')
        with self.assertRaises(ValueError):
            r.reduce_all(self.raw)

    def test_no_decision(self):
        a=self.raw['region']['records']
        i=next(i for i,s in enumerate(a) if s.startswith('DECISIONS '))
        a[i]='DECISIONS 0'
        with self.assertRaises(ValueError):
            r.reduce_all(self.raw)

    def test_unmatched(self):
        a=self.raw['reverse']['records']
        i=next(i for i,s in enumerate(a) if s.startswith('DISK 0 '))
        a[i]='DISK 0 2 1 1 32 1 2'
        with self.assertRaises(ValueError):
            r.reduce_all(self.raw)

    def test_guards(self):
        x=json.loads((E/'regression.json').read_bytes())
        self.assertEqual(len(x['compat']),12)
        self.assertEqual(x['excluded']['pins']['start.json'],x['fault'][1]['pins']['start.json'])
        self.assertEqual([z['sector'] for z in x['fault']], [34816]*3+[132864])
        for z in x['compat']:
            level,count,_=z['case']
            self.assertEqual(z.get('decisions',0)>0,level=='raid1' and count==2)
