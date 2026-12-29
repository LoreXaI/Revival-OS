# SPDX-License-Identifier: GPL-3.0-or-later
"""Run from this directory. No NAS, simulator installation or private input."""
import json
import math
from pathlib import Path
import tempfile
import unittest

if __package__:
    from . import opt02 as sim
else:
    import opt02 as sim


class Checks(unittest.TestCase):
    def setUp(self):
        self.data = sim.load()

    def test_digest(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp)/'copy.json'
            f.write_bytes((sim.EVIDENCE/'data.json').read_bytes()+b' ')
            with self.assertRaises(ValueError):
                sim.load(f)

    def test_replay(self):
        self.assertEqual(sim.report(self.data), json.loads((sim.EVIDENCE/'report.json').read_bytes()))

    def test_admission(self):
        self.data['windows']['LDMIA-U'] = self.data['windows']['LDMIA-R-U']
        with self.assertRaises(ValueError):
            sim.report(self.data)

    def test_u02_only(self):
        selected = self.data['windows']['LDMIA-U']
        self.assertEqual(selected['total']['span_ms'], 49400)
        self.assertAlmostEqual(sim.window(selected)['total']['logical_MiB'], 3783.0625)
        projection = sim.report(self.data)['conditional'][-1]
        self.assertAlmostEqual(projection['contrasts']['LDMIA -> LDMIA-U']['saved_points'],
                               3.915227610193604)
        selected['series'].pop()
        with self.assertRaisesRegex(ValueError, 'series length'):
            sim.report(self.data)

    def test_continuity(self):
        self.data['windows']['LDMIA-R']['series'][1]['progress_KiB'][0] += 1
        with self.assertRaisesRegex(ValueError, 'continuity'):
            sim.report(self.data)

    def test_accounting(self):
        self.data['windows']['LDMIA-R-U']['series'][0]['members'][1]['merged'] += 1
        with self.assertRaisesRegex(ValueError, 'merged'):
            sim.report(self.data)

    def test_cpu(self):
        self.data['windows']['REF']['series'][1]['ticks'][3] += 1
        with self.assertRaisesRegex(ValueError, 'ticks'):
            sim.report(self.data)

    def test_anchors(self):
        result = sim.report(self.data)
        self.assertEqual([round(result['physical'][t]['total']['cpu_ms_MiB'], 4)
                          for t in sim.VARIANTS], [28.7661, 14.0755, 14.0498, 12.1803, 12.8520])
        self.assertEqual([round(result['physical'][t]['total']['rate_MiB_s'], 2)
                          for t in sim.VARIANTS], [34.77, 71.02, 71.18, 79.47, 76.58])
        self.assertAlmostEqual(result['ram1_process_ms_MiB_by_pair_KiB']['128']['LDMIA'], 1.63694875)
        self.assertAlmostEqual(result['physical']['LDMIA-R-U']['total']['mean_KiB'], 202.56088334526123)

    def test_bridge(self):
        self.assertAlmostEqual(sim.ceiling(128, 24), 100.38677014802632)
        with self.assertRaisesRegex(ValueError, 'payload'):
            sim.ceiling(256, 20)
        self.data['ports']['0000:01:00.0']['lanes'] = 4
        with self.assertRaisesRegex(ValueError, 'link'):
            sim.report(self.data)

    def test_sensitivity(self):
        rows = sim.report(self.data)['conditional']
        result = rows[-1]['contrasts']['LDMIA-R -> LDMIA-R-U']
        self.assertAlmostEqual(result['saved_points'], 5.982288611502469)
        self.assertLess(result['all_interval_extremes_points'][0], 0)
        self.assertEqual(rows[1]['cpu_pct']['REF']*2, rows[-1]['cpu_pct']['REF'])

    def test_impossible_speed(self):
        profiles = sim.report(self.data)['physical']
        for target in [0, math.nan, 40, 120]:
            with self.assertRaises(ValueError):
                sim.projection(profiles, target)


if __name__ == '__main__':
    unittest.main()
