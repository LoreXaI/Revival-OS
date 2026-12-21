# SPDX-License-Identifier: GPL-3.0-or-later
import unittest
from eth06 import txcost as c
from eth06.transport import tx_work


class TxCost(unittest.TestCase):
    def setUp(self):
        self.bank = dict(xmit=6, busy=1, drop=0, linear=2, tso=2, segments=8,
                         descriptors=21, small=1, map_head=0, map_frag=0, map_tso=0,
                         continuous=True)

    def test_submit_vs_completed(self):
        work = tx_work(dict(good_frames_sent=10), c.native_counts(self.bank), 2*c.MIB)
        self.assertEqual(work['submitted_frames'], 11)
        self.assertEqual(work['descriptors_per_mac_frame'], 2.1)
        self.assertEqual(work['inferred_maps_per_MiB'], 6)
        self.assertEqual(work['linear_ok'], 1)
        self.assertIsNone(work['unmap'])
        self.assertIsNone(work['map_ok'])
        self.assertIsNone(tx_work()['linear_attempt_per_MiB'])

    def test_failed_or_discontinuous(self):
        self.assertIsNone(c.native_counts(dict(self.bank, map_head=1))['inferred_maps'])
        self.assertIsNone(c.native_counts(dict(self.bank, drop=1))['inferred_maps'])
        for change in (dict(continuous=False), dict(descriptors=15), dict(small=-1)):
            with self.assertRaises(ValueError):
                c.native_counts(self.bank | change)

    def test_prices(self):
        a = dict.fromkeys(c.EVENTS, 0)
        b = a | dict(map_single=20, unmap_single=20)
        self.assertFalse(c.distinguish(a, b)['single_count_contrast'])
        self.assertIsNone(c.sensitivity(b, dict(map_single=50), c.MIB)['total_ns_per_MiB'])
        budget = c.sensitivity(b, dict(map_single=50, unmap_single=10), 2*c.MIB)
        self.assertEqual(budget['total_ns_per_MiB'], 600)
        self.assertFalse(c.distinguish({}, b)['single_count_contrast'])
        self.assertIsNone(c.sensitivity({}, {}, c.MIB)['total_ns_per_MiB'])
        with self.assertRaises(ValueError):
            c.sensitivity(b, dict(map_single=-1), c.MIB)

    def test_equal_descriptors_different_dma_work(self):
        a = c.layout('driver', 46)
        b = c.layout('stack', 46, 46)
        self.assertEqual(a['descriptors'], b['descriptors'])
        self.assertEqual(a['map_single'] + a['map_page'], 46)
        self.assertEqual(b['map_single'] + b['map_page'], 92)
        self.assertEqual(c.layout('driver', 46, 3)['map_single'], 49)
        self.assertEqual(c.layout('stack', 46)['descriptors'], 46)
        self.assertFalse(c.distinguish(a, b)['single_count_contrast'])

    def test_driver_mac_balance(self):
        # Synthetic stream. Two SKBs contain four segments each.
        mac = dict(good_frames_sent=8, tx_packets=2, tx_bytes=8132, good_octets_sent=8560)
        self.assertEqual(c.frame_balance(mac)['residual_B'], 0)
        self.assertEqual(c.frame_balance(mac, header_B=54)['residual_B'], 72)
        self.assertIsNone(c.frame_balance({})['residual_B'])
        # Signed carry must not be used as evidence of drops.
        self.assertEqual(c.frame_balance(mac | dict(tx_packets=9))['extra_frames'], -1)

    def test_t0_v3_disjoint_lifetimes(self):
        bank = dict(self.bank, map_tso_ok=8, map_head_ok=3, map_frag_ok=1,
                    unmap_single=14, unmap_page=2, coherent_reclaim=7, linear_ok=1,
                    peak=16, stops=0, wakes=0, reclaim_locks=3, fresh_peak=True,
                    fill=[0,3,2,0,0,0,0,0], drain=[2,1,0,0,0,0,0,0])
        b = c.t0_window(bank)
        self.assertEqual((b['map_ok'],b['unmap'],b['reclaimed']), (12,16,23))
        self.assertEqual(b['map_minus_unmap'], -4)
        self.assertIsNone(b['ring']['time_weighted'])
        for bad in (dict(peak=15), dict(map_frag_ok=2), dict(reclaim_locks=4),
                    dict(fresh_peak=False), dict(linear_ok=0)):
            with self.assertRaises(ValueError):
                c.t0_window(bank | bad)

    def test_decoded_v3(self):
        bank = dict(xmit=2, busy=0, drop=0, linear=0, tso=1, segments=2,
                    descriptors=6, small=0, map_head_fail=0, map_frag_fail=0,
                    map_tso_fail=0, map_tso_ok=2, map_head_ok=1, map_frag_ok=1,
                    unmap_single=3, unmap_page=1, coherent_reclaim=2, linear_ok=0,
                    peak=6, stops=0, wakes=0, reclaim_locks=1, forced=0, tx_desc=6)
        o = dict(edges=[0,1,16,64,148,256,295,384], post_submit=[0,2]+[0]*6,
                 post_reclaim=[1]+[0]*7)
        capture = dict(schema='t0-h3-v3', totals=bank, occupancy=o, lost=2, bank=0,
                       source='ring_source', fit_allowed=False)
        row = c.decoded_window(capture, continuous=True, fresh_peak=True)
        self.assertEqual(row['tx']['map_ok'], 4)
        self.assertEqual(row['lost_polls'], 2)
        self.assertEqual(row['tx']['descriptors'], 6)
        bank['unmap_page'] = 0
        with self.assertRaises(ValueError):
            c.decoded_window(capture, continuous=True, fresh_peak=True)
