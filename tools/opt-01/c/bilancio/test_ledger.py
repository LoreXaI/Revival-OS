import json,unittest
from pathlib import Path
from replay import replay
class Ledger(unittest.TestCase):
    def setUp(self):
        self.x=json.loads(Path(__file__).with_name('inputs.json').read_text())
    def test_closure(self):
        o=replay(self.x)
        self.assertAlmostEqual(o['eth']['tx_ge0']['busy'],7.03125)
        self.assertAlmostEqual(o['copy']['stock_minus_direct']['net'],2.1441928)
        self.assertEqual(len(o['eth']),4)
        self.assertEqual([x['kernel_ticks'] for x in o['tick_deltas']['CTR_to_U8']],[6,13])
        for r in o['rows']:
            self.assertAlmostEqual(r['elapsed']-r['isolated'],r['delta_process']+r['delta_nonprocess_mixed'])
            self.assertAlmostEqual(r['elapsed'],r['residual_model_same_order']+r['isolated']+r['hidden_hypothesis'])
        self.assertAlmostEqual(o['rows'][4]['residual_model_same_order'],7.780747,places=5)
    def test_depth(self):
        self.x['service'][4]['depth']=2
        self.assertRaises(ValueError,replay,self.x)
    def test_cpu(self):
        self.x['service'][4]['global_ticks'][6]+=1
        self.assertRaises(ValueError,replay,self.x)
    def test_shift(self):
        self.x['service'][4]['hidden_ns']+=10
        self.assertRaises(ValueError,replay,self.x)
    def test_dose(self):
        self.x['layout'][0]['reads']+=1
        self.assertRaises(ValueError,replay,self.x)
    def test_tail(self):
        self.x['service'][0]['end_after_sink_ns']+=10
        self.assertRaises(ValueError,replay,self.x)
