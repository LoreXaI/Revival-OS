import unittest, json
from replay import build,base,demand,optimistic,serial,tx_cases

class Tests(unittest.TestCase):
    def test_depth(self):
        r=demand([1,2],[8,5],[9,10],11)
        self.assertEqual(r['occupancy_ns'],{0:4,1:4,2:3})
        self.assertEqual(r['max_recv_to_delivery_ms'],5/1e6)
        self.assertRaises(ValueError,demand,[2],[5],[4],6)
    def test_bound(self):
        a=([10,100],[48,1],150,5)
        self.assertEqual(optimistic(*a,1)['hidden_ms_MiB'],0)
        self.assertEqual(optimistic(*a,2)['hidden_ms_MiB'],5/49e6)
        self.assertEqual(optimistic(*a,2),optimistic(*a,4))
        self.assertEqual(optimistic(*a,2,0)['hidden_ms_MiB'],0)
    def test_serial(self):
        r=json.loads((base/'input/service.json').read_text())[0]
        r['depth']=2
        self.assertRaises(ValueError,serial,r,60)
        r['depth']=1
        r['delays_ns'][0]['total']+=1
        self.assertRaises(ValueError,serial,r,60)
    def test_inputs(self):
        lines=(base/'input/tx.txt').read_text().splitlines()
        lines[2]=lines[2].rsplit(' ',1)[0]
        self.assertRaises(ValueError,tx_cases,lines)
    def test_ledger(self):
        x=build()
        self.assertAlmostEqual(x['B1']['elapsed_ms_MiB'],81.85323563)
        self.assertEqual([r['worker_ticks'] for r in x['service']],[176,166,168,169,164,182])
        self.assertEqual([r['peak'] for r in x['physical_ordinary']],[2,16])
        for r in x['service']:
            self.assertIsNone(r['tx_service_ns'])
            self.assertAlmostEqual(sum(r['ms_MiB'].values()),r['elapsed_ms_MiB'])
            self.assertLess(r['model']['QD2_512KiB']['max_gain_pct'],r['model']['2']['max_gain_pct'])
            self.assertEqual(r['model']['1']['hidden_ms_MiB'],0)
