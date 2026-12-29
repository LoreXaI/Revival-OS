# SPDX-License-Identifier: GPL-3.0-or-later
"""Unit checks on REF only. Never run or manufacture a variant series."""
from pathlib import Path
import json
import math
import tempfile
import unittest

import profiles as p


class ProfilesTest(unittest.TestCase):
    def setUp(self):
        self.src = (p.DATA/'REF.json').read_bytes()
        self.s = json.loads(self.src)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root/'REF.json').write_bytes(self.src)

    def test_ref_only(self):
        d = p.read(self.root)
        self.assertEqual(list(d), ['REF'])
        r = d['REF']['total']
        self.assertAlmostEqual(r['rate_MiB_s'],35.976342,places=5)
        self.assertAlmostEqual(r['cpu_ms_MiB'],27.790238,places=5)
        contrast = p.compare(r,r)
        self.assertEqual(contrast['cpu_saving_pct'],0)
        self.assertEqual(contrast['rate_gain_pct'],0)
        for row in contrast['fixed_rate_sensitivity']:
            self.assertEqual(row['global_core_points_saved'],0)

    def test_not_a_variant(self):
        (self.root/'C4.json').write_bytes(self.src)
        with self.assertRaises(ValueError):
            p.read(self.root)

    def test_bad_profile(self):
        for key in ('dose_MiB','busy_ms','busy_pct','span_s','rate_MiB_s','cpu_ms_MiB'):
            x = json.loads(self.src)
            x['total'][key] += 1
            with self.subTest(key=key),self.assertRaises(ValueError):
                p.validated(x['total'])

    def test_bad_partition_and_metadata(self):
        for key in ('parent_sha256','limits','halves','intervals'):
            d = json.loads(self.src)
            d[key] = d[key][1:]
            (self.root/'REF.json').write_text(json.dumps(d))
            with self.subTest(key=key),self.assertRaises(ValueError):
                p.read(self.root)

    def test_cost_not_rate(self):
        a,b = self.s['halves']
        gain = p.compare(a,b)
        target, = [v for v in gain['fixed_rate_sensitivity'] if v['rate_MiB_s']==32]
        self.assertAlmostEqual(target['global_core_points_saved'],
            100*32*(b['busy_ms']/b['dose_MiB']-a['busy_ms']/a['dose_MiB'])/1000)
        self.assertAlmostEqual(gain['rate_gain_pct'],
            100*(a['dose_MiB']*b['span_s']/(a['span_s']*b['dose_MiB'])-1))

    def test_single_cap(self):
        if not (p.SIM/"sim08/release/pacing.py").is_file():
            self.skipTest("set RAID1_SIM to the pinned tools/kirkwood-sim")
        models=p.load(p.SIM)
        rate=math.floor(self.s['total']['rate_MiB_s']*1024)/1024
        rows=p.project(models,rate,32)['models']
        self.assertEqual(set(rows), {'native','100ms','carry','drbd','drbd_dynamic','drbd_open_control'})
        wider=p.project(models,rate,32,31)['models']
        # The 25 MiB/s ceiling already holds without feedback at four slots.
        for mode in ('drbd_open_control','drbd','drbd_dynamic'):
            self.assertLess(rows[mode]['rate_MiB_s'],26)
            self.assertGreater(wider[mode]['rate_MiB_s'],31)
        for name, row in rows.items():
            self.assertLessEqual(abs(row['rate_MiB_s']-
                row['dose_KiB']*1e6/(1024*row['end_us'])),.000051)
            self.assertLessEqual(row['done10_KiB'],row['done100_KiB'])
            if name.startswith('drbd'):
                self.assertEqual(row['dose_KiB'],128*1024)
                self.assertGreaterEqual(row['end_us'],511*10000)
                self.assertNotIn('waits',row)
            else:
                self.assertEqual(row['dose_KiB'],8191*64)
                self.assertGreaterEqual(row['waits'],row['consecutive_waits_same_issued'])


if __name__ == '__main__':
    unittest.main()
