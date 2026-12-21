from pathlib import Path
import unittest

import full


class TestFull(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = full.read(Path(__file__).with_name('sources.json'), full.SOURCES)['windows']
        cls.off = cls.rows[-1]

    def test_off(self):
        off = self.off
        self.assertEqual(off['id'], 'sys01-e08-standby-perf-aa-01-1')
        self.assertEqual(full.irq_bounds(off)['outer'], 2845)
        self.assertEqual(full.irq_bounds(off)['inner'], 1824)
        parts = full.counts(off, 'plain')
        self.assertEqual((parts['tx'],parts['rx'],parts['hooks']),(35756,2389,516))
        self.assertEqual(parts['events'],52886)
        self.assertEqual(parts['reserve_events'],66108)
        self.assertEqual(full.counts(off,'whole_guard')['events'],56836)

    def test_redistribution(self):
        for x in self.rows:
            item = full.counts(x,'plain')
            for name in ('equal','skew'):
                e, p = zip(*full.loads(item,name))
                self.assertEqual((sum(e),sum(p)),(item['events'],item['polls']))
        self.assertEqual(full.check_caps([[(35000, 1), (5000, 1)]],[32768,32768]), [0,0])

    def test_ceilings(self):
        self.assertEqual(full.margin(1),2)
        self.assertEqual(full.margin(26216),32770)
        self.assertEqual(full.space([262144,262144]),int(27.5*2**20))
        self.assertEqual(full.space([524288]),int(21.75*2**20))
        for bad in ([524288,32768], [1048576], [4096], []):
            with self.assertRaises(ValueError):
                full.space(bad)

    def test_counts(self):
        d = full.report(self.rows)['summary']
        self.assertEqual(d['plain']['by_bank']['mirror'][65536],[28,23])
        self.assertEqual(d['whole_guard']['by_bank']['mirror'][65536],[28,0])
        self.assertEqual(d['dense']['by_bank']['mirror'][131072],[28,28])
        self.assertEqual(d['stress']['by_bank']['mirror'][262144],[28,27])
        self.assertEqual(d['poll_overflow']['by_bank']['one'][524288],[20,0])

    def test_timeline(self):
        self.assertEqual(full.peak({1:2,3:1},2),2)
        self.assertIsNone(full.overflow_ns({1:2,3:1},3))
        self.assertEqual(full.overflow_ns({1:2,3:1},2),3)
        for wave in ('submit','recv'):
            s=full.timeline(self.off,'plain',wave)
            self.assertEqual(sum(s.values()),52886)
            self.assertIsNone(full.overflow_ns(s,65536))
        with self.assertRaises(ValueError):
            full.timeline(self.off,'whole_guard','recv')
