"""Fast assertions on the frozen output. Run replay.py --verify for actual C."""
import json
from pathlib import Path
import tempfile
import unittest

from .replay import EXCLUSIONS, PINS, pinned


class Layouts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data=json.loads(Path(__file__).with_name('extract.json').read_bytes())

    def test_scope(self):
        self.assertTrue(self.data['host_model_only'])
        self.assertEqual(self.data['source_sha256'],PINS)
        self.assertEqual(self.data['checks_skip'],1008)
        self.assertEqual(self.data['exclusions'],list(EXCLUSIONS))
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            (root/'raid10.c').write_text('wrong revision')
            with self.assertRaises(ValueError):
                pinned(root,'raid10.c')

    def test_guard_and_failfast(self):
        rows=self.data['raid1']
        for n in ('3','4'):
            self.assertEqual(rows[n]['native'],rows[n]['hdd128'])
        for depth in ('1','4','12'):
            a,b=rows['2']['native'][depth],rows['2']['hdd128'][depth]
            self.assertEqual(a['order'],'0'*12)
            self.assertEqual(a['failfast'],'1'+'0'*11)
            self.assertEqual(b['failfast'],'1'*12)
        self.assertEqual(rows['2']['hdd128']['12']['order'],'0'+'1'*11)

    def test_excluded(self):
        for n,row in self.data['raid1'].items():
            for label,case in row.items():
                if label=='all_others_busy':
                    continue
                self.assertEqual(len(case['skip']),2**int(n))
                self.assertTrue(case['skip'].endswith('-'))
                for mask,d in enumerate(case['skip'][:-1]):
                    self.assertLess(int(d),int(n))
                    self.assertFalse((1<<int(d)) & mask)

    def test_idle_ties_and_no_idle(self):
        for n,row in self.data['raid1'].items():
            ssd=row['ssd128']
            self.assertEqual(ssd['1']['order'],'01'*6)
            self.assertEqual(ssd['12']['order'],''.join(str(min(i,int(n)-1)) for i in range(12)))
        self.assertEqual(self.data['raid1']['4']['ssd128']['4']['order'],'0123'*3)

    def test_model_and_consumer(self):
        for n,row in self.data['raid1'].items():
            self.assertEqual(row['whatif_hdd128'],row['ssd128'])
            fast=row['all_others_busy']
            self.assertEqual(fast['native'],[0,0,0,0])
            self.assertEqual(fast['whatif_hdd128'],[0,1,0,1])
            self.assertEqual(fast['hdd128'],fast['whatif_hdd128' if n=='2' else 'native'])

    def test_near(self):
        for i,row in enumerate(self.data['n2_chunk_pair_sector']):
            d=2*(i%2)
            self.assertEqual(row,[i,d,d+1,256*(i//2)])
