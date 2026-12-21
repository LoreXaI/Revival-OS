"""Public controls, including interrupted and drifted observations."""
from copy import deepcopy
import json
from pathlib import Path
import unittest

from .replay import descriptors, examine, replay


class ReplayTest(unittest.TestCase):
    evidence = Path(__file__).resolve().parents[6] / 'wiki/docs/testing/evidence/eth06'

    def load(self, name):
        return json.loads((self.evidence/'resume-v2'/name).read_bytes())

    def test_summary(self):
        result = replay(self.evidence)
        self.assertEqual(result['objectives'], 38)
        self.assertFalse(result['stock_started'] or result['fit_allowed'] or result['scored'])
        self.assertEqual(result['observed_change_after_read_cs'], [[110,826],[2529,2964]])
        self.assertEqual(result['controls']['N']['extra_fds'], 2)
        self.assertEqual(result['controls']['C']['extra_fds'], 0)

    def test_examine(self):
        raw = self.load('examine.json')
        for label, change in (
                ('array', lambda r: r['frames'][1]['counters']['md'].__setitem__(0, 0)),
                ('member', lambda r: r['frames'][1]['counters']['part0'].__setitem__(0, 0)),
                ('unknown', lambda r: r['frames'][3]['members'][1].update(power='unknown')),
                ('early', lambda r: r['events'][0].update(first_visible_after_end_cs=[1,2])),
                ('generation', lambda r: r['frames'][3].update(generation=r['frames'][2]['generation'])),
                ('physical', lambda r: r['events'][1].update(physical_wake_time=5781))):
            row = deepcopy(raw)
            change(row)
            with self.subTest(label=label), self.assertRaises(ValueError):
                examine(row)

    def test_descriptors(self):
        raw = self.load('fd.json')
        for label, change in (
                ('deadline', lambda r: r['C']['guard'].update(halt_ns=25_000_000_000)),
                ('fd', lambda r: r['N']['fds'].__setitem__(3, 66)),
                ('traffic', lambda r: r['N'].update(read_B=1)),
                ('different phase', lambda r: r['N']['horizons_ns'].__setitem__(1, [1,2])),
                ('post', lambda r: r['C']['guard']['roles']['irq'].update(
                    first_post_send_reply_after_end_ns=[-1,0]))):
            row = deepcopy(raw)
            change(row)
            with self.subTest(label=label), self.assertRaises(ValueError):
                descriptors(row)
