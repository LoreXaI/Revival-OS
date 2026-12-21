# SPDX-License-Identifier: GPL-3.0-or-later
"""Historical W02/W03 only. No acquisition."""
from pathlib import Path
import unittest

try:
    from eth06.qk_tcp import ack_runs
except ImportError:
    import ack_runs
import eth06


class AckRuns(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        evidence=Path(eth06.__file__).resolve().parents[4]/'wiki/docs/testing/evidence/eth06'
        cls.report=ack_runs.report(evidence)
        cls.arms=[a for b in cls.report['batches'].values() for a in b['arms'].values()]

    def test_domain(self):
        self.assertEqual(self.report['new_acquisitions'],0)
        self.assertEqual(len(self.arms),8)
        self.assertEqual(sum(a['read1'] is None for a in self.arms),3)
        for key in ('n','conditional_hits','half_window_hits'):
            self.assertEqual(sum(a['following'][key] for a in self.arms),72)

    def test_groups(self):
        self.assertEqual([x['following']['tx_runs'] for x in self.arms],
                         [[22,22,2],[16,16,2],[11,11,23],[22,22,2],
                          [11,11,23],[10,10,2],[11,11,23],[11,11,23]])

    def test_bounds(self):
        for a in self.arms:
            r=a['following']
            low,high=r['cut_ack_range_B']
            self.assertEqual(high,2*r['K']*1448)
            self.assertEqual(low,r['end_B']-a['W_B'])
            self.assertEqual(high==low,r['residual_B']<1448)
            self.assertTrue(all(i<j<k for i,j,k in r['frame_indices']))


if __name__=='__main__':
    unittest.main()
