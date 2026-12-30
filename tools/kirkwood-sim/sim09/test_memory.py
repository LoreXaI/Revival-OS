import json
from pathlib import Path
import unittest

from sim09.memory import evaluate


class MemoryTest(unittest.TestCase):
    def setUp(self):
        base = Path(__file__).resolve().parents[3] / 'wiki/docs/testing/evidence/h3-timing/v1'
        self.data = {k: json.loads((base/(k+'.json')).read_bytes()) for k in ('profile','rx_controls')}
        self.result = evaluate(self.data)

    def test_orders(self):
        s = self.result['align_saved_ns_16MiB']
        self.assertEqual(s['128']['conditional_sum'], [-266805, 367190])
        self.assertEqual(s['112']['conditional_sum'], [456690, 721840])

    def test_page(self):
        cases = self.result['page_vs_20']
        for fs in ('tmpfs','ext4'):
            first, rewrite = cases[fs+'_first'], cases[fs+'_rewrite']
            self.assertLess(max(first['margin_ns'][2]), 0)
            self.assertGreater(min(first['margin_ns'][1]), 0)
            self.assertLess(max(first['margin_ns'][0]), 20000000)
            self.assertIsNone(rewrite['refill_break_even_ns'])
            self.assertLess(max(rewrite['margin_ns'][0]), 0)
        self.assertEqual(cases['tmpfs_seed']['residual_B'], 64*4096+37)
        self.assertEqual(cases['ext4_first']['residual_B'], 130*4096+37)

    def test_pressure(self):
        pressure = self.result['pressure_23_vs_0']
        self.assertEqual([(r['extra_allocstall'], r['extra_scan']) for r in pressure.values()],
                         [(133,4406),(112,-3485)])
        self.assertNotIn('stress', pressure)
        self.data['rx_controls']['guest_pressure']['ab'][0]['held_B'] += 4096
        with self.assertRaises(ValueError):
            evaluate(self.data)

    def test_reject(self):
        self.data['profile']['fit_allowed'] = True
        with self.assertRaises(ValueError):
            evaluate(self.data)
