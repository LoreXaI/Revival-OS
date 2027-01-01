"""Contrasts preserved across revisions of the guest/model, without model fitting."""
import unittest

from . import report


class HistoricalControls(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        d = report()
        cls.inputs = d['workload']
        cls.rx = d['physical']
        cls.baselines = d['controls']
        cls.pacing = d['pacing']

    def test_release(self):
        image = self.inputs['release']
        self.assertTrue(image['p1'].startswith('67d1d758'))
        self.assertTrue(image['source'].startswith('464d73db'))
        self.assertEqual(list(image['delta']), ['/etc/revival/release'])
        self.assertEqual(self.inputs['RC2_idle_pct'], dict(closed=5.11651,overview=5.473091))

    def test_ports(self):
        by_port = self.rx['ETH06_84a_by_port']
        self.assertEqual([by_port[f'eth06-84a-rx-{kind}-ge{port}']['total_retrans']
                          for kind in ('solo','dual') for port in (0,1)], [28,53,313,303])
        self.assertFalse(any(r['total_retrans'] for r in by_port.values() if r['role']=='tx'))
        switch = self.rx['PHY01_TX_R8000_GE0_MTU1500_4MiBs']
        self.assertEqual([(r['peer'],r['reverse']) for r in switch],
                         [('ryzen',1921), ('i3',725), ('i3',918), ('ryzen',2013)])
        self.assertFalse(any(r['total_retrans'] for r in switch))
        both = self.rx['GE0_duplex_free_256_MiB_each']
        self.assertEqual(both['NAS_to_Ryzen']['rwnd_us'], 0)
        tx = both['Ryzen_to_NAS']
        self.assertEqual((tx['rwnd_us'], tx['busy_us'], tx['retrans'], tx['dsack']),
                         (4849000,5443000,58,40))
        self.assertFalse(both['overlap_nas']['all_body_80pct'])

    def test_window_time_not_zero_window(self):
        doses = self.rx['i3_direct_GE1_FULL_256_MiB']
        sums = doses['combined']
        self.assertEqual([sums[k] for k in ('n','retrans','dsack','peer_host_probes','rto')],
                         [12,279,279,311,0])
        self.assertEqual([doses['by_ring'][r]['retrans'] for r in ('128','160','256')], [59,77,143])
        self.assertEqual(self.rx['earlier_GE1_error_excluded']['frame_rx_errors'], 30)
        self.assertEqual([doses['by_mode'][m]['rwnd_pct_busy'] for m in ('free','burst')],
                         [86.066853,26.450537])
        self.assertEqual(sum(r['mode']=='free' and r['rwnd_us']>0 and not r['nas_host_to_zero']
                             for r in doses['rows']), 3)
        for r in doses['rows']:
            self.assertEqual(r['snd_mss_B'], [1448,1448])
            self.assertEqual(r['snd_wnd_edges_B'][0], 65160)

    def test_data_credit_close(self):
        d = self.baselines['guest_ARM926']
        self.assertEqual(len(d['A_held_ACK']), 2)
        for r in d['A_held_ACK']:
            self.assertTrue(r['ack_in_ns'] < r['first_copy_ns'] < r['ack_out_ns'])
            self.assertEqual((r['drops'], r['repeated_B']), (0,376))
        for size,n in [(24576,7),(32768,4),(49152,4)]:
            r = d['B_G5_effective_rcvbuf_B'][str(size)]
            self.assertEqual([r[k] for k in ('cases','copies','at_credit','at_write','dsack_after')],
                             [4,n,n,0,n])
            self.assertEqual(r['lengths_B'], [1448])
        self.assertEqual(d['D_HTTP']['immediate'], dict(retrans=36,zero_payload=36))
        self.assertEqual(d['D_HTTP']['drain']['retrans'], 0)
        self.assertEqual([(r['begin_snd'],r['firstbytes']) for r in d['MEM04_sndbuf_step']],
                         [(48640,46336),(48642,65536),(48642,65536),(48640,46336)])

    def test_internal_holes_are_not_credit_edges(self):
        d = self.baselines['physical_NAS_TX']
        self.assertEqual(d['C_READ47']['min_margin'], 1600376)
        self.assertEqual(d['C_READ47']['hole_sizes_B'], [9*1448,9*1448,12*1448])
        self.assertEqual(d['B2'], dict(total_retrans=526, bytes_retrans=526*1448,
                         total_rto=1, dsack_dups=0, ooo_at_pc=35, data_seg_delta=526))
        pauses = d['MEM03_SMB']['max_sink_gap_ns_when_no_retrans']
        self.assertEqual(len(pauses), 4)
        self.assertGreater(min(pauses), 2_000_000_000)

    def test_not_a_service_win(self):
        d = self.baselines['synthetic']
        self.assertEqual((d['SIM07B_trim_phases'],d['SIM07B_gains']), (448,0))
        left,right = d['SIM07C_extreme']
        self.assertEqual((left['events'],right['events']), (247,61))
        self.assertGreater(left['after_drain_MiB_s'], right['after_drain_MiB_s'])
        self.assertEqual([r['dropped'] for r in d['MEM04_deficit'] if r['ring']==512], [0,1064])

    def test_pacing(self):
        d = self.pacing['physical']
        rows = d['GE0_RX_COPY_off_256_MiB']
        for ref,hr in ((rows[0],rows[1]),(rows[3],rows[2])):
            self.assertLess(hr['delivered_MiB_s']/ref['delivered_MiB_s'], 1.003)
            self.assertGreater(hr['excess_ns'], ref['excess_ns'])
        self.assertEqual(d['GE0_TX_T0_85']['bank']['tso'], 1096)
        model = self.pacing['synthetic']
        self.assertEqual(model['TSO_32_aligned']['lengths'], [75,32])
        self.assertEqual(model['TSO_first_pass']['107']['64'], [64,0])
        paused = self.pacing['guest_ARM926_MEM04_TX_4MiB']['paused']
        self.assertLess(paused['2048']['tx_task_ms'], paused['auto']['tx_task_ms'])
        self.assertGreater(paused['2048']['tx_busy_ms'], paused['auto']['tx_busy_ms'])
        self.assertGreater(paused['2048']['tail_ms'], paused['auto']['tail_ms'])
