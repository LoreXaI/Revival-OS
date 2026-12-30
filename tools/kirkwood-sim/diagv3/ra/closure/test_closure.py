"""Public evidence verification, optionally repeat full private reduction."""
import copy
from hashlib import sha256
import json
import os
from pathlib import Path
import runpy
import sys
import unittest

HERE=Path(__file__).resolve().parent
EVIDENCE=HERE.parents[4]/'wiki/docs/testing/evidence/diag-v3/v2/ra.json'
sys.path.insert(0,str(HERE))
try:
    API=runpy.run_path(str(HERE/'reduce.py'))
finally:
    sys.path.pop(0)

class Closure(unittest.TestCase):
    def setUp(self):
        self.data=json.loads(EVIDENCE.read_text())
        self.rows=self.data['runs']

    def test_digest(self):
        self.assertEqual(sha256(EVIDENCE.read_bytes()).hexdigest(),
                         '63ad05528d5e5d73e29b97a51edd4d8f6bfe13fd011c784065de9d5fcb72a057')
        self.assertEqual(self.data['pins'],API['PINS'])
        self.assertFalse(self.data['fit_allowed'])
        self.assertEqual(set(self.rows),set(API['RUNS']))
        API['validate'](self.rows)

    def test_orders_and_client(self):
        for kind,n,expected in [('nfs',640,[480,32,96,0,None]),
                                ('reverse',640,[480,96,32,0,480]),
                                ('ordinary',320,[480,64,128,32,512])]:
            with self.subTest(kind=kind):
                row=self.rows[kind]
                self.assertEqual(row['rpc_read'],n)
                self.assertEqual([x['pages'] for x in row['stages']],expected)
                self.assertEqual(row['restored_block_bytes'],16384)
                self.assertEqual(row['read_mib'],40)
        normal=self.rows['ordinary']['states']
        self.assertEqual(normal[-1]['hits']-normal[-2]['hits'],19)

    def test_eio_and_reader(self):
        eio=self.rows['eio']
        self.assertEqual(eio['states'][2]['breaks'],322)
        self.assertEqual(eio['eio']['reset_grants'],4)
        self.assertEqual(eio['eio']['before_pages'],16)
        local=self.rows['local']
        self.assertEqual(local['dual']['other'],145)
        self.assertEqual(local['dual']['rounds'],18)
        self.assertEqual(local['interrupt']['pages_after_ref'],32)
        self.assertEqual(local['pressure']['grants'],23)
        self.assertEqual(self.rows['pressure']['pressure']['grants'],23)
        self.assertEqual(self.rows['pressure']['vmstat']['pgscan_direct'],[0,368])

    def test_reject_mutations(self):
        for kind,key,field,value in [
            ('nfs','filecache','allocations',[0,2]),('eio','eio','errno',0),
            ('local','dual','other',0),('pressure','vmstat','oom_kill',[0,1]),
            ('local','interrupt','sigkill',0),('local','conflict','latched',0)]:
            with self.subTest(field=field):
                bad=copy.deepcopy(self.rows)
                bad[kind][key][field]=value
                with self.assertRaises(ValueError):
                    API['validate'](bad)

    def test_public_allowlist(self):
        lines=['RA mode=0 hits=0 grant=0 first=0 breaks=0 conflicts=0 other=0']
        self.assertEqual(len(API['rows'](lines,'RA')),1)
        self.assertEqual(API['rows']([lines[0]+' trailing-text'],'RA'),[])

    @unittest.skipUnless(os.environ.get('V3_RA_RAW'),'private archive')
    def test_private_replay(self):
        self.assertEqual(API['reduce'](Path(os.environ['V3_RA_RAW'])),self.data)

if __name__=='__main__':
    unittest.main()
