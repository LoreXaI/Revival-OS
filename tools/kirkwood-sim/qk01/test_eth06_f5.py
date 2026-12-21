# SPDX-License-Identifier: GPL-3.0-or-later
"""Only synthetic observations. No physical input or access to the reserve."""
import unittest

try:
    from eth06 import f5
except ImportError:
    import f5  # Staged standalone in the laboratory before integration.


def synthetic(plan):
    rows = []
    for case in f5.WINDOWS:
        t = 32*f5.NS//case['rate_MiB_s']
        rows.append(dict(case, status='complete', out=23552, retrans=0, endpoint_mss=[1448]*2,
                         acked_B=32*f5.MIB, received_B=32*f5.MIB, body_ns=t-20, first_ns=10,
                         drain_ns=10, pre_ns=100, post_ns=100, ticks=[5,0,9,0,0,6,0,0],
                         tick_ns=10_000_000, irq=3584, tx_frames=23552, tx_skb=3072,
                         rate_match=True, headroom=True))
    return dict(session_id=f5.SESSION, manifest_sha256='1'*64, fit_allowed=False,
                source_kind='synthetic', boot_vs_development='same', scope_verified=True,
                forecast_sha256=f5.file_digest(plan), rows=rows)


class F5(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = f5.freeze()

    def setUp(self):
        self.data = synthetic(self.plan)
        self.rows = self.data['rows']

    def score(self):
        return f5.review(self.data, self.plan)

    def test_locked(self):
        self.assertEqual(f5.file_digest(self.plan),
                         'a954cd184e59d7f407d3e77a8237f4f51e1723ab7aa6d5ebb1b0e71cb4837415')
        self.assertEqual(self.plan['segments'], dict(continuous=23173, burst=23552))

    def test_burst(self):
        s = self.score()
        self.assertEqual(s['geometry_only'], 'burst')
        self.assertEqual(s['order_s'], ['same']*3)
        self.assertEqual(s['order_per_MiB'], 'forecast_tie')
        self.assertEqual(s['by_rate']['4']['summary']['continuous']['mae'], 379/32)
        self.assertEqual(s['by_rate']['8']['summary']['burst']['exact'], 3)
        self.assertEqual(s['rows'][0]['scale_errors']['driver8']['irq_per_MiB']['absolute'], 0)
        self.assertFalse(s['promotion'])

    def test_continuous_then_mixed(self):
        for row in self.rows:
            row['out'] = 23173
        self.assertEqual(self.score()['geometry_only'], 'continuous')
        self.rows[0]['out'] = 23552
        self.assertEqual(self.score()['geometry_only'], 'mixed')

    def test_retrans_not_excluded(self):
        self.rows[1].update(out=23556, retrans=4)
        row = self.score()['rows'][1]
        self.assertEqual(row['errors_per_MiB']['burst']['signed'], -4/32)
        self.assertEqual(row['corrected_errors_per_MiB']['burst']['signed'], 0)
        self.assertFalse(row['inside_geometry_range'])

    def test_clock_stress(self):
        self.rows[0]['out'] *= 2
        self.rows[3]['out'] *= 3
        self.rows[4].update(pre_ns=None)
        s = self.score()
        self.assertEqual(s['order_s'], ['overlap', 'inversion','missing'])
        self.assertEqual(s['geometry_only'], 'burst')
        self.assertEqual(s['rows'][1]['busy_stress_ns_per_MiB'],
                         [(10**8-200)/32,3*10**8/32])

    def test_masks(self):
        for key, bad in [('endpoint_mss',[1448,1452]),('out',None),('acked_B',100),
                         ('rate_match',False),('headroom',False),('received_B',None)]:
            row = self.rows[1]
            old = row[key]
            row[key] = bad
            self.assertEqual(self.score()['geometry_only'], 'insufficient')
            row[key] = old

    def test_stop(self):
        self.rows[0] = dict(f5.WINDOWS[0],status='interrupted')
        for i in range(1,6):
            self.rows[i] = dict(f5.WINDOWS[i],status='unstarted')
        s = self.score()
        self.assertEqual(s['geometry_only'], 'insufficient')
        self.assertEqual(s['by_rate']['4']['scored'], 0)
        self.assertEqual(s['order_s'], ['missing']*3)

    def test_secondary_unknown_and_zero(self):
        self.rows[0].update(irq=None, ticks=None, tx_frames=0, retrans=None)
        row = self.score()['rows'][0]
        self.assertIsNone(row['scale_errors']['stack']['irq_per_MiB'])
        self.assertIsNone(row['scale_errors']['stack']['tx_frames_per_MiB']['absolute_pct'])
        self.assertIsNone(row['corrected_errors_per_MiB']['burst'])
        self.assertEqual(self.score()['geometry_only'], 'burst')

    def test_order_and_coverage(self):
        self.rows[2], self.rows[3] = self.rows[3], self.rows[2]
        with self.assertRaises(ValueError):
            self.score()
        self.data['rows'] = self.rows[:1]
        with self.assertRaises(ValueError):
            self.score()

    def test_identity(self):
        for key, bad in [('session_id','ETH06-F4-R'),('fit_allowed',True),
                         ('forecast_sha256','0'*64),('scope_verified',False),
                         ('manifest_sha256','not-sha')]:
            with self.assertRaises(ValueError):
                f5.review(dict(self.data, **{key:bad}), self.plan)

    def test_invalid_counter(self):
        for bad in (-1, True, 0.1):
            self.rows[0]['out'] = bad
            with self.assertRaises(ValueError):
                self.score()

    def test_minimal_projection(self):
        tx = dict(ticks=[0]*8,tick_ns=1e7, progress_ns=[8*f5.NS], start_to_first_block_ns=3,
                  drain_ns=4, pre_upper_ns=4, post_upper_ns=5)
        sender = dict(delta=dict(bytes_acked=32*f5.MIB, data_segs_out=23552, total_retrans=0),
                      ends=[dict(snd_mss=1448)]*2)
        obs = dict(window_id=f5.WINDOWS[0]['id'],sender=sender,
                   receiver=dict(delta=dict(bytes_received=32*f5.MIB)))
        row = dict(f5.WINDOWS[0],fit_allowed=False, source='ge0', target='ryzen', tx=tx,
                   transport=obs, MiB=32, rate_match=True, headroom=True)
        self.rows[0] = f5.project(row)
        self.assertEqual(self.score()['geometry_only'], 'burst')
        self.assertNotIn('transport', self.rows[0])
        with self.assertRaises(ValueError):
            f5.project(dict(row, source='i3'))


if __name__ == '__main__':
    unittest.main()
