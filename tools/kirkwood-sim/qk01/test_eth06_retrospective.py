# SPDX-License-Identifier: GPL-3.0-or-later
import json
import unittest

from eth06 import retrospective as t
from eth06.geometry import profile


class Retrospective(unittest.TestCase):
    def test_unknown_counts(self):
        self.assertIsNone(t.solutions(0, 0, 1448, 376))
        self.assertIsNone(t.solutions(2, None, 1448, 376))
        self.assertIsNone(t.classify({}, 1448)['average_B'])
        self.assertIsNone(t.classify({'total_retrans':0, 'bytes_retrans':0}, 1448)['equal_dsack_count'])

    def test_integral_counts(self):
        self.assertFalse(t.solutions(2, 1, 1448, 376)['compatible'])
        self.assertFalse(t.solutions(2, 3000, 1448, 376)['compatible'])
        self.assertFalse(t.solutions(2, 2000, 1448, 376)['compatible'])
        self.assertTrue(t.solutions(2, 2896, 1448, 1448)['compatible'])
        self.assertIsNone(t.solutions(2, 2896, 1448, 1448)['short_count'])
        # Same aggregate can have several distinct decompositions.
        self.assertEqual(t.solutions(12, 1448*12-192, 1448, 1384)['short_count'], 3)
        self.assertEqual(t.solutions(12, 1448*12-192, 1448, 1416)['short_count'], 6)

    def test_replay(self):
        expected = json.dumps(t.reduce_all(), sort_keys=True, indent=2, allow_nan=False)+'\n'
        self.assertEqual((t.HERE/'score.json').read_bytes(), expected.encode())
        self.assertEqual(json.loads((t.HERE/'burst.json').read_bytes()), profile())

    def test_p0(self):
        d = t.reduce_all()['p0']
        self.assertEqual([d['r'+str(i)]['alternatives']['136']['short_count']
                          for i in range(1,9)], [0,9,11,10,5,3,8,0])
        self.assertEqual(d['r1']['alternatives']['136']['last_B'],480)
        self.assertTrue(all(v['nfs']['full_mss_residual_B'] < 0 for v in d.values()))

    def test_offered_load(self):
        f = t.reduce_all()['f1']
        self.assertEqual(f['groups']['rx_paced']['tail_match'], 6)
        for case in f['cases'].values():
            if case['group']=='rx_free':
                self.assertFalse(case['full_or_tail']['compatible'])
            if case['group']=='rx_paced':
                self.assertEqual(case['original_segment_residual'], 0)
                self.assertEqual(case['global_probes'],case['flow']['n'])

    def test_history(self):
        d = t.reduce_all()
        self.assertEqual(d['r4']['S']['matching_intervals']+d['r4']['D']['matching_intervals'],27)
        self.assertEqual(d['r4']['c2']['smb']['one_short_8MiB'], 2)
        self.assertEqual(d['r5']['excluded_receiver_only'],6)
        aa = d['mem03']['m03c-solo-aa-01']
        self.assertEqual(aa['1']['receiver_ooo_positive'], 8)
        self.assertEqual(aa['0']['max_gap_index'],{'4':4})
        self.assertEqual(aa['1']['counts']['dsack_count_match'],0)


    def test_population_and_offsets(self):
        d = t.reduce_all()
        self.assertEqual(d['alternative_constant_tails_B'], [1384,1416,1432,1440,1444,1446])
        self.assertEqual(d['controls']['b1-geometry-01']['nonzero_deficits'], [64]*3)
        ends = [e for v in d['p0'].values() for e in v['edges']]
        self.assertEqual([e['ack_remainder_B'] for e in ends if e['ack_remainder_B']], [59])
        self.assertEqual(sum(e['request_remainder_B'] for e in ends), 0)
        self.assertEqual([d['prospective'][str(n)]['last_B'] for n in (120032,120048,120064)],
                         [1432,1448,16])
        for i in range(2,8):
            variants = d['p0']['r'+str(i)]['alternatives']
            self.assertEqual([k for k,v in variants.items() if v['compatible']], ['136'])

    def test_same_release_different_writes(self):
        g = t.reduce_all()['geometry']
        self.assertTrue(all(v['per_write']['tail_byte_residual']==0 for v in g.values()))
        self.assertEqual(g['pair32']['per_release']['tail_byte_residual'], 536)
        self.assertEqual(g['pair32']['host_probes'], 14)
        self.assertEqual(g['pair32']['retrans'], 1)

    def test_bad_input(self):
        with self.assertRaises(ValueError):
            t.solutions(0, 1, 1448, 376)
        with self.assertRaises(ValueError):
            t.solutions(1, 1, 1448, 1449)
        with self.assertRaises(ValueError):
            t.screen_geometry([])
        rows = json.loads((t.HERE/'native.json').read_bytes())['rows']
        with self.assertRaises(ValueError):
            t.f1_report(rows[:-1]+[rows[0]])
        rows[0]['mss_B'][1] -= 1
        with self.assertRaises(ValueError):
            t.f1_report(rows)
