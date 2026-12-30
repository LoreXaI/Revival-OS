"""Public and private checks. Never boots a guest."""
import copy
import json
import os
from pathlib import Path
import importlib.util
import unittest

spec=importlib.util.spec_from_file_location('unroll_replay',Path(__file__).with_name('replay.py'))
replay=importlib.util.module_from_spec(spec)
spec.loader.exec_module(replay)

class Order(unittest.TestCase):
    def test_require_proof(self):
        sequence=['ORDER-ARMED-2','ORDER-2-eio','OK eio','ORDER-RESTORED-0','PASS-RA']
        replay.check_order(sequence,'eio')
        with self.assertRaises(ValueError):
            replay.check_order(sequence,'eio',3)
        for n in range(len(sequence)):
            with self.subTest(n=n), self.assertRaises(ValueError):
                replay.check_order(sequence[:n]+sequence[n+1:],'eio')
        with self.assertRaises(ValueError):
            replay.check_order(sequence,'pressure')

    def test_template(self):
        base=(replay.BASE.parent/'guest.sh').read_text()
        payload=replay.activate(base)
        self.assertIn('echo 2 > "$order"',payload)
        self.assertEqual(payload.count('grep -qx 2 "$order"'),3)
        self.assertEqual(payload.count('grep -qx 0 "$order"'),2)
        payload=replay.activate(base,3)
        self.assertIn('echo 3 > "$order"',payload)
        self.assertEqual(payload.count('grep -qx 3 "$order"'),3)
        with self.assertRaises(ValueError):
            replay.activate(base,1)
        with self.assertRaises(ValueError):
            replay.activate(base.replace('/mnt/fixture seed',''))

class Evidence(unittest.TestCase):
    order=2
    filename='unroll.json'
    def setUp(self):
        self.data=json.loads((replay.PUBLIC/self.filename).read_text())
        self.rows=self.data['runs']

    def test_original_fixture(self):
        self.assertEqual(self.data['pins'],replay.original.PINS)
        self.assertEqual(self.data['order'],self.order)
        self.assertEqual(self.data['reference_sha256'],replay.REF)
        self.assertFalse(self.data['fit_allowed'])
        replay.check_local(self.rows,self.order)
        original=replay.reference()['runs']
        for k,r in self.rows.items():
            self.assertEqual(r['fixture_sha256'],original[k]['fixture_sha256'])
            self.assertEqual(r['sources']['fixture.c'],original[k]['sources']['fixture.c'])
            self.assertEqual(r['sources']['guest.py'],original[k]['sources']['guest.py'])
            self.assertNotEqual(r['sources']['guest.sh'],original[k]['sources']['guest.sh'])

    def test_unchanged_control_observations(self):
        ref=replay.reference()['runs']
        for k,r in self.rows.items():
            self.assertEqual(r['states'],ref[k]['states'])
        for key in ('conflict','advice','dual','interrupt'):
            self.assertEqual(self.rows['local'][key],ref['local'][key])
        self.assertEqual(self.rows['eio']['eio'],ref['eio']['eio'])
        self.assertEqual(self.rows['pressure']['pressure']['grants'],23)
        self.assertEqual(self.data['guest_build']['kernel'],replay.KERNEL)
        self.assertEqual(self.data['build_sha256'],replay.BUILD)

    def test_reject(self):
        for kind,name,key,value in [('eio','eio','errno',0),('local','dual','other',0),
                                    ('pressure','vmstat','oom_kill',[0,1]),
                                    ('local','interrupt','sigkill',0)]:
            mutation=copy.deepcopy(self.rows)
            mutation[kind][name][key]=value
            with self.subTest(name=name), self.assertRaises(ValueError):
                replay.check_local(mutation,self.order)
        mutation=copy.deepcopy(self.rows)
        mutation['eio']['order_readback']=[0,1,0]
        with self.assertRaises(ValueError):
            replay.check_local(mutation,self.order)

    @unittest.skipUnless(os.environ.get('V3_UNROLL_RAW'),'private archive')
    def test_private(self):
        self.assertEqual(replay.reduce(Path(os.environ['V3_UNROLL_RAW'])),self.data)

class Plug(Evidence):
    order=3
    filename='plug.json'

    def test_distinct(self):
        old=json.loads((replay.PUBLIC/'unroll.json').read_text())
        self.assertEqual(self.data['guest_build'],old['guest_build'])
        for kind,row in self.rows.items():
            previous=old['runs'][kind]
            self.assertNotEqual(row['console_sha256'],previous['console_sha256'])
            self.assertNotEqual(row['sources']['guest.sh'],previous['sources']['guest.sh'])
            self.assertEqual(row['fixture_sha256'],previous['fixture_sha256'])
            self.assertEqual(row['order_readback'],[0,3,0])

    @unittest.skipUnless(os.environ.get('V3_PLUG_RAW'),'private plug archive')
    def test_private(self):
        folder=Path(os.environ['V3_PLUG_RAW'])
        self.assertEqual(replay.reduce(folder,self.order),self.data)
        with self.assertRaises(ValueError):
            replay.reduce(folder,2)

if __name__=='__main__':
    unittest.main()
