import json
from pathlib import Path
import unittest

import loaded


class Bounds(unittest.TestCase):
    def setUp(self):
        self.rx = dict(mib=1, first_ns=1, elapsed_ns=160, start_mono_ns=100, gaps_ns=[10]*15)

    def test_partial(self):
        marker = lambda a, b: dict(start_ns=a, stop_ns=b, mask=31, reason='ok', fallback=0, rc=0)
        cycles = [marker(10, 70), marker(101, 111), marker(120, 139), marker(255, 290)]
        self.assertEqual(loaded.match(self.rx, cycles),
                         dict(complete=[2], partial=[1, 3], duration_ns=[19]))
        with self.assertRaises(ValueError):
            loaded.match(self.rx, cycles[::-1])
        with self.assertRaises(ValueError):
            loaded.match(self.rx, [dict(cycles[1], fallback=1)])

    def test_absence(self):
        self.assertEqual(loaded.match(self.rx, []), dict(complete=[], partial=[], duration_ns=[]))


class Physical(unittest.TestCase):
    def setUp(self):
        source = (Path(__file__).resolve().parents[2] /
                  'wiki/docs/testing/evidence/opt-03/load-v1/ge0.json')
        self.turns = json.loads(source.read_text())

    def test_incomplete_overlap(self):
        turn = self.turns['native']
        turn['phase_qualification'] = True
        with self.assertRaisesRegex(ValueError, 'overlap'):
            loaded.replay(turn)

    def test_missing_full(self):
        turn = self.turns['event']
        turn['doses'][2]['rx']['verified'] = False
        with self.assertRaisesRegex(ValueError, 'integrity'):
            loaded.replay(turn)

    def test_no_return(self):
        self.turns['event']['restored'] = False
        with self.assertRaisesRegex(ValueError, 'incomplete'):
            loaded.replay(self.turns['event'])
