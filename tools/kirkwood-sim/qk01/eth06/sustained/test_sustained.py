# SPDX-License-Identifier: GPL-3.0-or-later
from itertools import combinations
import unittest

from . import EDGES, NS, measure, minimum
from .scenarios import GIB, playback, transfer


class Sustained(unittest.TestCase):
    def test_sliding_exhaustive(self):
        for count in range(6):
            for ticks in combinations(range(1, 10), count):
                totals = [i*i for i in range(count+1)]
                for width in range(1, 11):
                    brute = min(sum(2*j+1 for j,t in enumerate(ticks)
                                    if start < t <= start+width)
                                for start in range(11-width))
                    got = minimum([0, *ticks], totals, 10, width)
                    self.assertEqual(got['bytes'], brute, (ticks, width))

    def test_gap_between_aligned_windows(self):
        rows = [(0, NS//2, 1), (NS//2, 7*NS//4, 2)]
        result = measure(rows, 2)
        self.assertEqual(result['minima']['1']['bytes'], 0)
        self.assertIsNone(result['minima']['5'])
        self.assertEqual(result['gap_offset_B'], 1)

    def test_censoring(self):
        result = measure([(0, NS, 5)], 7, stop=7*NS, phase=[NS, 2*NS], reference_Bps=5)
        self.assertFalse(result['complete'])
        self.assertEqual(result['tail_censored_ns'], 6*NS)
        self.assertIsNone(result['latency']['p99_ns'])
        self.assertTrue(result['recovery']['censored'])
        self.assertEqual(measure([], 10, stop=NS)['longest_gap_ns'], NS)

    def test_latency_rank_and_overlap(self):
        rows = [(200*i, 200*i+i+1, i+1) for i in range(100)]
        self.assertEqual(measure(rows, 100)['latency'], dict(count=100, p99_ns=99, max_ns=100))
        self.assertEqual(measure(rows, 100, phase=[201, 400])['latency']['count'], 1)

    def test_recovery_requires_consecutive_bins(self):
        rows = [(i*NS, (i+1)*NS, b) for i,b in enumerate((1, 10, 18, 27, 36))]
        out = measure(rows, 36, phase=[0, NS], reference_Bps=10)
        self.assertEqual(out['recovery']['confirmed_ns'], 4*NS)
        self.assertIsNone(measure(rows, 36)['recovery'])

    def test_invalid(self):
        for rows in ([(0, 0, 1)], [(1, 3, 1), (2, 5, 2)], [(0, 1, True)],
                     [(0, 1, 1), (1, 2, 1)], [(0, 1, 3)], [(0, 1, 1)]):
            with self.assertRaises(ValueError):
                measure(rows, 2)
        with self.assertRaises(ValueError):
            measure([(0, 1, 2)], 2, stop=3)

    def test_offsets(self):
        self.assertEqual(len(transfer(4*GIB)['crossings']), 2)
        for edge in (*EDGES, 3*GIB):
            probe = transfer(8*GIB, edge)
            self.assertEqual(probe['gap_offset_B'], edge)
            self.assertEqual(probe['minima']['5']['bytes'], 0)
            self.assertEqual(len(probe['crossings']), 3)

    def test_audio_alone_not_diagnostic(self):
        starved, decoder = playback(starve=True), playback(decoder=True)
        for case in (starved, decoder):
            self.assertEqual(case['audio_gap_ns'], 0)
            self.assertEqual(case['video_gap_ns'], 3*NS)
        self.assertEqual(starved['delivery']['minima']['5']['bytes'], 0)
        self.assertEqual(decoder['delivery'], playback()['delivery'])
        self.assertGreater(decoder['delivery']['minima']['5']['bytes'], 0)

    def test_first_pause_and_worst_pause_are_distinct(self):
        result = measure([(0, NS//2, 4), (NS//2, NS*2, 8)], 8)
        self.assertEqual(result['gap_offset_B'], 4)
        self.assertEqual(result['first_gap_ge_500ms']['offset_B'], 0)
        self.assertEqual(result['count_ge_500ms'], 2)

    def test_clock_uncertainty(self):
        from .replay import bank_control
        bank = dict(source='ring_source', schema='t0-h3-v4', saved=10, seen=30,
                    lost=0, polls=[dict(entry_ns=1281+i*5, body_return_ns=1283+i*5)
                                   for i in range(10)])
        report = bank_control(bank)
        self.assertEqual(report['certain'], 2)
        self.assertEqual(report['possible_including_certain'], 3)
        self.assertEqual(report['unobserved'], 20)
        with self.assertRaises(ValueError):
            bank_control(dict(bank, source='physical'))
        with self.assertRaises(ValueError):
            bank_control(dict(bank, lost=1))

    def test_alignment_excludes_startup(self):
        from .replay import cadence
        rows = [(0, NS, 8 << 20), (NS, 2*NS, 9 << 20), (2*NS, 4*NS, 10 << 20)]
        stats = cadence(rows)
        self.assertEqual((stats['aligned_8MiB'], stats['other']), (1, 1))
        self.assertEqual(stats['offset_B'], 9 << 20)
        self.assertIsNone(stats['from_2_to_4GiB']['median_ns'])
