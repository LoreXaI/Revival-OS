# SPDX-License-Identifier: GPL-3.0-or-later
import unittest
from eth06.geometry import predict, evidence, profile, MIB, hypothesis


class Burst(unittest.TestCase):
    def test_constant_load(self):
        for row in profile()['cases']:
            self.assertEqual(row['releases']*row['period_ns'], 8_000_000_000)
            self.assertEqual(row['releases']*row['release_B'], row['payload_MiB']*MIB)
        self.assertEqual([predict(k)['per_write']['last_B'] for k in ('32','64','128')],
                         [912,376,752])
        self.assertEqual(predict('pair32')['per_release'], predict('64')['per_write'])
        self.assertEqual(predict('pair32')['period_ns'], predict('64')['period_ns'])
        self.assertEqual(hypothesis(1448,1448)['last_B'],1448)

    def test_distinguish_release(self):
        tx = dict(delta=dict(total_retrans=3, bytes_retrans=1128, bytes_acked=32*MIB,
                             data_segs_out=512*46+3, dsack_dups=3,total_rto=0),
                  ends=[dict(snd_mss=1448)]*2,host_global=dict(TCPLossProbes=4))
        r=evidence(predict('pair32'), tx)
        self.assertEqual(r['per_release']['tail_byte_residual'], 0)
        self.assertNotEqual(r['per_write']['tail_byte_residual'], 0)
        # 2 x 23 and 46: the segment count alone cannot separate these.
        for key in ('per_write','per_release'):
            self.assertEqual(r[key]['original_segment_residual'], 0)
        tx['delta'].update(total_retrans=0,bytes_retrans=0)
        self.assertIsNone(evidence(predict('32'),tx)['per_write']['tail_byte_residual'])
        tx['ends'][1] = dict(snd_mss=1460)
        with self.assertRaises(ValueError):
            evidence(predict('64'), tx)
