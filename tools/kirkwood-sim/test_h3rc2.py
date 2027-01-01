"""Regression of the independent RC2 series, including its standby assumptions."""
from copy import deepcopy
import unittest

import h3rc2


class RC2(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows, cls.disks, cls.old, _ = h3rc2.read()

    def test_pair(self):
        campaign, result = h3rc2.build(self.rows, self.disks, self.old)
        self.assertEqual(len(campaign.data['windows']), 8)
        self.assertEqual(len({r['session_id'] for r in campaign.data['runs']}), 1)
        self.assertEqual(result['historical_sim09_closed']['total_ticks'], 12045)
        for key, busy, wait, tasks in [('closed',617,0,1102), ('overview',660,3,1097)]:
            v = result['views'][key]
            self.assertEqual((v['busy_ticks'],v['total_ticks'],v['ticks']['iowait'],v['tasks']),
                             (busy,12059,wait,tasks))
            self.assertEqual(v['dashboard_connections_at_edges'], [0]*5)
            self.assertEqual(sum(r['busy_ticks'] for r in v['intervals']), busy)
        self.assertEqual(result['overview_minus_closed_pp'], round(4300/12059,6))
        self.assertIsNone(result['cpu_cycles'])
        self.assertFalse(result['fit_allowed'] or result['causal'])
        self.assertEqual(result['power_probes_by_role'],
                         dict(closed=[4,4], between_windows=[1,1], open=[4,4]))

    def test_standby(self):
        for key in ('closed','between_windows','open'):
            for field in ('observed_wakes','smart_attempts','smart_acquisitions','sampled_uptime_seconds'):
                disks = deepcopy(self.disks)
                disks[key]['health_end']['members'][1][field] += 1
                with self.assertRaises(ValueError):
                    h3rc2.standby(disks)
        disks = deepcopy(self.disks)
        disks['between_windows']['block']['md']['reads'] = 1
        with self.assertRaises(ValueError):
            h3rc2.standby(disks)
