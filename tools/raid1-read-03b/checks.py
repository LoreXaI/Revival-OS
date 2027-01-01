"""Portable acceptance checks on the frozen READ-03B campaign, without a guest."""
import gzip
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

T = Path(__file__).resolve().parent
E = T.parents[1] / 'wiki/docs/testing/evidence/raid1-read-03/native-v1'
P1 = '464d73db847e8dc7cf052d7cfb195f2ac49827eff6c28b15b79bf20a881fdd4a'
H3 = 'ec53dde349cdddf75a1e0826d65916186d1b6cc6eeeba1ae9cee4a63dda08f87'

def data(name):
    return json.loads((E / (name + '.json')).read_bytes())

runs = data('guest')['runs']
c = runs['compact']
final = c['qualify']['doses']

class Replay(unittest.TestCase):
    def test_build(self):
        with tempfile.TemporaryDirectory() as work:
            for name, key, case, modes in [('wide','diag','confirm',[0,1,3,4,5,6,7]),
                                           ('compact','trial','qualify',[0,1,3,4,8])]:
                kit = data('kits')[name]
                b, a = kit['build'], kit['audit']
                self.assertEqual(b['controller'],runs[name][case]['keeper'])
                self.assertEqual(b['artifacts']['obj/mm/readahead.o'],data('objects')[key]['sha256'])
                self.assertEqual(b['modes'],modes)
                self.assertEqual(b['compared_modules'],50)
                self.assertTrue(b['disarmed'] and b['rootfs_identical'])
                self.assertFalse(b['device_authorized'] or b['signed_for_device'] or b['usb_write'])
                self.assertEqual(a['forward'],b['forward'])
                self.assertEqual((a['rollback'],b['rollback']),(H3,H3))
                self.assertEqual((a['p1'],b['p1'],b['return_p1']),(P1,P1,P1))
                self.assertEqual((a['independent_files'],a['negative_controls']),(7,60))
                self.assertEqual([x['interrupted_recovery_cases'] for x in a['simulations'].values()],[258]*4)
                for path in E.glob('*.patch.gz'):
                    raw = gzip.decompress(path.read_bytes())
                    self.assertEqual(sha256(raw).hexdigest(),b['series'][path.stem])
                    (Path(work)/path.stem).write_bytes(raw)
            for script, args in [('complexity',[work]),('precedents',[])]:
                report = subprocess.check_output([sys.executable,'-B',T/(script+'.py'),*args])
                self.assertEqual(json.loads(report),data(script))
            self.assertTrue(data('complexity')['8_compact']['halved']['lines'])

    def test_boot(self):
        boots = [b for g in runs.values() for b in g.values()]
        self.assertEqual(len(boots),29)
        self.assertEqual(sum(len(x['doses']) for x in boots),139)
        self.assertEqual({x['boot']['root_md'] for x in boots},{P1})
        self.assertEqual(len({x['boot']['kernel'] for x in boots}),7)
        for f in data('failures').values():
            self.assertEqual(f['observations'][-1],'FINISH rc=1')
        for d in runs['wide']['hot']['doses']:
            self.assertEqual([p for k,p in d['hot_kib_resident_pages']],[2048]*10)

    def test_open(self):
        self.assertEqual(c['auto']['doses'][0]['tail'],
                         [[f,i,n] for f in range(2) for i,n in enumerate([32,128,96,64])])
        self.assertEqual([s[4] for s in c['cuts']['doses'][0]['states']],
                         [12,12,12,26,26,26,42,42,42,42,42,69])
        self.assertEqual(c['dual8']['doses'][0]['checks'],['PASS-DUAL readers writer BDI'])
        check, mem, err = c['stress8']['doses']
        self.assertEqual(check['states'][-1][4],0)
        for x in (mem,err):
            self.assertEqual(x['states'][0][4],0)
            self.assertGreater(x['states'][-1][4],0)

    def test_continuity(self):
        self.assertEqual(final[5]['final']['grants'],0)
        self.assertEqual(final[7]['final']['grants'],1057)
        nfs = final[11:]
        self.assertEqual([r['mode'] for r in nfs],[0,3,8,0,8,3,0])
        self.assertTrue(all(d['service']=='nfs' and d['time_us']['calls']==2112 for d in nfs))
        for d in (nfs[2], nfs[4]):
            self.assertGreater(d['final']['last']-262144,263*256)
            self.assertLess(d['final']['maxgap'],384)
            self.assertGreater(d['time_us']['p99'],max(r['time_us']['p99'] for r in nfs if not r['mode']))
        for d in (nfs[1], nfs[5]):
            self.assertLess(d['final']['last']-262144,164*256)

if __name__ == '__main__':
    unittest.main()
