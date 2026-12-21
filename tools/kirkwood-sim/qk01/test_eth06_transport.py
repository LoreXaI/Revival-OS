# SPDX-License-Identifier: GPL-3.0-or-later
import unittest
from eth06.transport import MIB, reduce_pair


def trial():
    spec = dict(id='f1', source='ge0', target='i3', port=1, MiB=2, rate_MiB_s=0)
    details = {}
    for role, base in (('tx', 100), ('rx', 80000000)):
        def snap(t, n):
            tcp = dict(inode=1, cookie='a', sample_ns=t+1, reply_ns=t+2, wqueue=0,
                       rqueue=0, notsent_bytes=0, total_retrans=n,
                       bytes_acked=n*2*MIB if role=='tx' else 0,
                       bytes_received=n*2*MIB if role=='rx' else 0)
            return dict(tcp=tcp, begin_ns=t, end_ns=t+3, nic=dict(ifindex=1, tx_bytes=n),
                        ticks=[n,0,0,n,0,0,0,0], **{'global':{'InCsumErrors':n}})
        details[role] = dict(spec, role=role, schema='eth06-v1', verified=True, hz=100,
                             peer_port=2, before=snap(base,0), after=snap(base+40000000,1),
                             start_ns=base+4, first_io_ns=base+5, first_block_ns=base+6,
                             progress_ns=[base+10000000,base+20000000],
                             end_ns=base+20000000, drained_ns=base+20000001,
                             gap_ns=1, lag_ns=0, cpu_ns=1000000)
    return dict(spec=spec, details=details, status='complete', unconfirmed=[])


class Endpoint(unittest.TestCase):
    def reduce(self, r):
        return reduce_pair(r, {'tx':'one','rx':'two'})

    def test_separate_clocks(self):
        r = self.reduce(trial())
        self.assertIsNone(r['rate_match'])
        self.assertEqual(r['tx']['host_busy_ns_per_MiB'], 5000000)
        self.assertEqual(r['tx']['process_cpu_ns_per_MiB'], 500000)
        self.assertEqual(r['rx']['progress_ns'], r['tx']['progress_ns'])
        self.assertEqual(r['transport']['ratios']['retrans_per_acked_MiB'], .5)
        self.assertIsNone(r['transport']['ratios']['retrans_per_data_seg_out'])
        self.assertEqual(r['transport']['sender']['host_global']['TcpInCsumErrors'], 1)
        self.assertNotIn('cookie', str(r))

    def test_invalid_flow(self):
        for key, value in (('cookie','b'), ('inode',0), ('bytes_acked',1), ('rqueue',1)):
            case = trial()
            case['details']['tx']['after']['tcp'][key] = value
            with self.assertRaises(ValueError):
                self.reduce(case)
        for key, value in (('peer_port',3), ('verified',False), ('progress_ns',[0,0])):
            case = trial()
            case['details']['rx'][key] = value
            with self.assertRaises(ValueError):
                self.reduce(case)

    def test_tail_is_conditional(self):
        from eth06.transport import burst_tail
        data = self.reduce(trial())
        sender = data['transport']['sender']
        for end in sender['ends']:
            end['snd_mss'] = 1448
        delta = sender['delta']
        delta.update(total_retrans=9, bytes_retrans=3384, dsack_dups=9)
        self.assertEqual(burst_tail(data)['tail_residual_B'], 0)
        self.assertIsNone(burst_tail(data)['host_loss_probes'])
        delta['bytes_retrans'] = 9*1448
        self.assertEqual(burst_tail(data)['tail_residual_B'], 9*(1448-376))
        sender['ends'][1]['snd_mss'] = 1460
        self.assertIsNone(burst_tail(data)['tail_residual_B'])
        sender['ends'][1]['snd_mss'] = 1448
        delta.update(total_retrans=0, bytes_retrans=0)
        self.assertIsNone(burst_tail(data)['tail_residual_B'])
