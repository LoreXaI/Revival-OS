import unittest

from .cb128 import geometry, capacity, crossover
from .resolution import budget, quiet


class Screen(unittest.TestCase):
    def test_return_full_map(self):
        for n in range(20,129):
            row = geometry(n)
            self.assertEqual(row['copied_B'], n-6)
            self.assertEqual(row['device_B'], 1536)
            self.assertLessEqual(n, row['prefix_B'])
            self.assertEqual(row['prefix_B'] % 32, 0)
        self.assertEqual(geometry(72)['prefix_ranges'],55)
        self.assertEqual(geometry(72)['full_ranges'],76)
        for n in [19,129]:
            with self.assertRaises(ValueError):
                geometry(n)

    def test_limits(self):
        self.assertEqual(capacity(5, 5*1536), 0)
        self.assertEqual(capacity(5, 5*128), 5)
        self.assertEqual(capacity(5, 2*128+3*1536), 2)
        self.assertIsNone(crossover(0,5,0))
        self.assertEqual(crossover(1,5,10,100),150)
        with self.assertRaises(ValueError):
            crossover(6,5,0)

    def test_noise_floor(self):
        small = budget(256,100,622,255/16,0)
        large = budget(1024,100,622,255/16,0)
        self.assertAlmostEqual(small['min_net_ns_per_event'],4*large['min_net_ns_per_event'],places=2)
        self.assertEqual(budget(256,100,622,255/16,.1)['min_net_ns_per_event'],
                         budget(1024,100,622,255/16,.1)['min_net_ns_per_event'])
        self.assertLess(budget(1024,30,622,255/16,0)['remaining_s_before_drain'],0)

    def test_idle_only(self):
        data = dict(ordinary=dict(closed=None), p4_derived_closed=dict(busy_pct=9.09), c96_open={})
        self.assertIsNone(quiet(data)['ordinary_closed'])
        row = dict(busy_pct=5., total_ticks=3000, busy_ticks=150, tasks=6, elapsed_cs=3000)
        data['ordinary']['closed'] = dict(intervals=[row]*4,busy_pct=5.,total_ticks=12000,
                                          busy_ticks=600,tasks=24,elapsed_cs=12000)
        q = quiet(data)
        self.assertFalse(q['causal'])
        self.assertEqual(q['ordinary_closed']['scaled_busy_ms']['1'],50)
        data['ordinary']['closed']['tasks'] += 1
        with self.assertRaises(ValueError):
            quiet(data)

    def test_scales_do_not_adjust_measurements(self):
        from .resolution import sensitivity
        idle = dict(intervals=[dict(busy_pct=v) for v in (1, 2, 3, 4)])
        tx = dict(doses=[dict(mib=256, assumed_AA_ms_MiB=0, body_s=2,
                              net_ms={'500':5})])
        mem = dict(refill_ns=[100], page_vs_20=dict(tmpfs_first=dict(
            margin_ns=[[4000000,3999999,0,-1]])))
        x = sensitivity(idle, tx, mem)
        self.assertEqual(x['guard_signal_pp_by_ns']['500'], .25)
        self.assertEqual(x['constant_standby_equivalent_ms'], [20,40,60,80])
        self.assertEqual(x['tmpfs_first_16MiB_plus_37_min_count_20ms']['100'], [5,6,None,None])
        self.assertFalse(x['applied_to_loaded_measurements'])
        self.assertNotIn('sensitivity',idle)
