"""Recompute the sealed extracts and exercise the contrast boundaries."""
from pathlib import Path
import sys
import unittest

from rx import HERE, analyze, cpu, json, mixed94, read, solo95


ROOT = Path(sys.argv.pop(1)) if len(sys.argv)>1 else HERE.parents[3]/'wiki/docs/testing/evidence/eth06'


class Replay(unittest.TestCase):
    def test_replay(self):
        actual = analyze(ROOT)
        self.assertEqual(json.dumps(actual, sort_keys=True, indent=2)+'\n',
                         (HERE/'results.json').read_text())
        self.assertEqual(actual['profile']['rx_coal_ticks_at_historical_tclk'],781)
        self.assertEqual(actual['solo95']['R1_minus_control']['rearm_on']['global_ms'],-80)
        pairs = actual['mixed94']['R1_minus_control'].values()
        self.assertTrue(all(c['rx_process_ms_MiB'] < 0 and c['retrans'] > 0
                            for c in pairs))
        self.assertEqual(sum(c['global_ms'] > 0 for c in pairs), 3)
        self.assertEqual(actual['sensitivity']['time_to_128_frames_at_1G_us'][1518],
                         1574.912)

    def test_global(self):
        self.assertEqual(cpu([1,0,2,7,9,3,4,0]),100)
        self.assertRaises(ValueError,cpu,[0]*8)

    def test_mismatch(self):
        rows = read(ROOT,'flows')
        x = next(r for r in rows if r['position']==35)
        x['selectors'] = '001/010'
        self.assertRaises(ValueError,mixed94,rows)
        obs = read(ROOT,'observed')['rows']
        obs[2]['admitted'] = False
        self.assertRaises(ValueError,solo95,obs,read(ROOT,'decision'))


if __name__ == '__main__':
    unittest.main()
