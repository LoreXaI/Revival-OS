# SPDX-License-Identifier: GPL-3.0-or-later
from pathlib import Path
import json
import unittest
from profiles import project

class Profiles(unittest.TestCase):
    def setUp(self):
        self.data=json.loads((Path(__file__).resolve().parents[7]/'wiki/docs/testing/evidence/eth06/web-storage-v1/inputs.json').read_bytes())

    def test_isolation(self):
        result=project(self.data)
        self.assertEqual(len(result['grid']),243)
        for r in result['grid']:
            a,b,c,d=r['busy_pct']
            self.assertAlmostEqual(c-a,d-b,places=4)
            if r['eligible']==0: self.assertEqual([a,b],[c,d])
            if not r['tx_share'] and not r['extra_stat_s']: self.assertEqual([a,c],[b,d])
        self.assertEqual(result['discovery_separate']['saved_tasks_18'],378)

    def test_bad_trace(self):
        self.data['discovery']['results'][0]['tasks']-=1
        with self.assertRaises(ValueError): project(self.data)

    def test_incomplete(self):
        self.data['web']['results'].pop(0)
        with self.assertRaises(ValueError): project(self.data)

    def test_no_recalibration(self):
        folder=Path(__file__).resolve().parents[7]/'wiki/docs/testing/evidence/eth06/web-storage-v1'
        result=project(self.data)
        self.assertFalse(result['fit_allowed'])
        self.assertEqual(result,json.loads((folder/'forecast.json').read_bytes()))
