# SPDX-License-Identifier: GPL-2.0
"""Controlli sui riepiloghi e sulla copertura fisica GE1 e GE0."""
import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location('tx_tlp',Path(__file__).with_name('reduce_tlp.py'))
tlp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tlp)


class Coverage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = tlp.build()

    def test_hist(self):
        bad = self.data['mac_excluded']
        self.assertEqual((bad['rx_errors'],bad['segment_gap'],bad['peer']['TCPFastRetrans']),
                         (30,30,30))
        self.assertEqual((bad['sender']['total_retrans'],bad['sender']['dsack_dups']), (32,2))
        hist = self.data['hist']
        self.assertEqual(hist['summary']['full'],9)
        self.assertEqual(hist['keeper_only']['full'],6)
        self.assertEqual(hist['keeper_only']['sender']['total_retrans'],58)
        self.assertEqual(hist['keeper_only']['peer']['TCPLossProbes'],61)
        control, = [d for d in hist['rows'] if d['case']=='v5-7']
        self.assertEqual((control['peer']['TCPLossProbes'],control['sender']['total_retrans']), (1,0))

    def test_counters(self):
        for key,n,size,probes in [('hist',99,108992,106), ('ring',279,309064,311)]:
            s = self.data[key]['summary']
            self.assertEqual((s['sender']['total_retrans'],s['sender']['dsack_dups'],
                              s['sender']['bytes_retrans'],s['peer']['TCPLossProbes']),
                             (n,n,size,probes))
            self.assertEqual(s['sender']['total_rto'],0)
            for k in ('TCPFastRetrans','TCPLossProbeRecovery','TCPTimeouts'):
                self.assertEqual(s['peer'][k],0)
            self.assertTrue(all(d['segment_gap']==0 and d['sender']['total_retrans']==
                                d['sender']['dsack_dups'] for d in self.data[key]['rows']))

    def test_enqueue(self):
        self.assertEqual(self.data['hist']['summary']['after_enqueue']['total_retrans'],0)
        self.assertEqual(self.data['ring']['summary']['after_enqueue'],
                         dict(total_retrans=3,dsack_dups=3,bytes_retrans=3576))
        d = self.data['ring']['rows'][0]
        with self.assertRaises(ValueError):
            tlp.summary([dict(d, enqueue=dict(d['enqueue'],total_retrans=999))])
        with self.assertRaises(KeyError):
            tlp.select({},['total_rto'])

    def test_geometry(self):
        g = self.data['geometry']
        self.assertEqual(g['period_blocks'],181)
        self.assertEqual([(d['case'],d['first_blocks'],d['payload_B']) for d in g['singles']],
                         [('v5-1',7,1184),('hr-0',153,1056),('a-2',3,1128),('b-5',8,112)])
        self.assertNotIn(1056,g['residuals_1_to_8_B'])

    def test_opt03(self):
        g = self.data['opt03_ge0']
        for k,r in [('native',2),('event',12)]:
            full, = [d for d in g[k]['rows'] if d['mode']=='full']
            self.assertEqual(full['complete_cycles'],0)
            self.assertEqual(full['sender']['total_retrans'],r)
            self.assertIsNone(full['observed_family'])


if __name__=='__main__':
    unittest.main()
