"""No device reads. Exercise normalization and evidence gates."""
from copy import deepcopy
import unittest

from long_test import COUNTS, reduce


class LongTest(unittest.TestCase):
    def setUp(self):
        disks = [dict(counts=dict.fromkeys(COUNTS, 2)) for _ in range(2)]
        left = dict(uptime_s=301, health_s=300, publication_utc_s=200, scheduled_role=0,
                    system_processes=42, disks=disks, ticks=dict(power_probe_ticks=5,
                    smart_acquisition_ticks=12, cache_and_policy_ticks=-1))
        right = deepcopy(left)
        right.update(uptime_s=600, health_s=589, publication_utc_s=501, system_processes=652)
        for disk in right['disks']:
            disk['counts']['power_probes'] += 10
        right['ticks']['power_probe_ticks'] += 320
        self.left = ('generation', left, [{}, {}])
        self.right = ('generation', right, [{}, {}])

    def test_scopes(self):
        window, = reduce([self.left,self.right])['windows']
        self.assertEqual((window['elapsed_s'],window['health_span_s']), (299,289))
        self.assertEqual(window['power_cpu_ms_per_probe'],160)
        self.assertIsNone(window['smart_cpu_ms_per_attempt'])
        self.assertEqual(window['system_births'],610)

    def test_split(self):
        with self.assertRaises(ValueError):
            reduce([self.left, ('new', *self.right[1:])])
        for key,value in [('publication_utc_s',200), ('health_s',299), ('uptime_s',700),
                          ('scheduled_role',1), ('system_processes',0)]:
            edge = deepcopy(self.right)
            edge[1][key] = value
            with self.assertRaises(ValueError):
                reduce([self.left, edge])
        self.right[1]['ticks']['power_probe_ticks'] = 1
        with self.assertRaises(ValueError):
            reduce([self.left, self.right])

    def test_published_edges(self):
        # Reconstruct the intervals from the two clocks, not the workload
        # percentages. The private disk counters are verified by long_test.py.
        import json
        from pathlib import Path
        root = Path(__file__).resolve().parents[2]
        data = json.loads((root/'wiki/docs/testing/evidence/opt-04/v1/long.json').read_bytes())
        replay = reduce(('series', e, [{}, {}]) for e in data['edges'])
        self.assertGreater(len(data['windows']), 0)
        for actual, expected in zip(replay['windows'], data['windows'], strict=True):
            for key, value in actual.items():
                if key != 'host_io':
                    self.assertEqual(value, expected[key])
            for role in expected['host_io']:
                self.assertEqual(set(role), {'reads','writes','flushes','discards',
                                             'read_sectors','written_sectors','busy_ms'})
                self.assertTrue(all(v >= 0 for v in role.values()))
