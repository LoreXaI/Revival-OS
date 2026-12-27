import base64
import hashlib
import unittest

from . import supplement95 as s


class Supplement(unittest.TestCase):
    def setUp(self):
        self.rows = [dict(spec=p, campaign='eth06-95', boot_sha256='0'*64,
                          manifest_sha256=str(i)*64, fit_allowed=False,
                          admitted=True, coverage=True, integrity=True,
                          postflight=True, released=True, probes_off=True,
                          outer_before=s.BASE, outer_after=s.BASE, metrics={},
                          inner_before=p['selectors'], inner_after=p['selectors'])
                     for i, p in enumerate(s.plan()[:4])]

    def test_schedule(self):
        rows = s.plan()
        self.assertEqual(len(rows), 12)
        for group in ('rx', 'smb', 'mixed'):
            self.assertEqual({r['selectors'] for r in rows if r['workload'] == group}, set(s.MODES))
        self.assertEqual(list(s.block('rx', self.rows)), list(s.MODES))

    def test_exclusions(self):
        for change in (dict(inner_before='001/001'), dict(inner_after='100/000'),
                       dict(outer_after=s.BOTH), dict(released=False), dict(integrity=False),
                       dict(campaign='94'), dict(probes_off=False), dict(coverage=None),
                       dict(admitted=False), dict(fit_allowed=True), dict(boot_sha256='b'*64)):
            with self.assertRaises(ValueError):
                s.block('rx', [dict(self.rows[0], **change)] + self.rows[1:])
        for rows in (self.rows[:3], self.rows[::-1], self.rows[:3]+[self.rows[1]]):
            with self.assertRaises(ValueError):
                s.block('rx', rows)

    def test_marginal(self):
        values = dict(zip(s.MODES, [30, 25, 28, 20]))
        self.assertEqual(s.contrasts(values), dict(rx=-5, napi=-2, rx_with_napi=-8,
                                               napi_with_rx=-5, joint=-10, interaction=-3))
        del values[s.RX]
        self.assertIsNone(s.contrasts(values)['interaction'])
        self.assertEqual(s.contrasts(values)['joint'], -10)

    def test_clocks(self):
        smb = dict(app_pc_ns=[100, 800], sinks_pc_ns=[130, 780])
        rx = dict(rx_inner_pc_ns=[90, 810])
        web = dict(start_ns=99999, end_ns=100200, pc_bound_ns=[140, 740], smb_sink_ns=[132, 783],
                   offsets_ns=list(range(1, 65)), tls='TLSv1.3', bytes=4*s.MIB,
                   sha256=hashlib.sha256(bytes(4*s.MIB)).hexdigest(), info=[None, None])
        output = s.concurrent(smb, rx, web)
        self.assertEqual(output['margins_pc_ns'], [10, 10, 40, 10])
        self.assertIsNone(output['https_nas_tx_retrans'])
        for bad in (dict(pc_bound_ns=[129, 740]), dict(pc_bound_ns=[130, 781]),
                    dict(offsets_ns=[1]), dict(sha256='x')):
            with self.assertRaises(ValueError):
                s.concurrent(smb, rx, dict(web, **bad))
        with self.assertRaises(ValueError):
            s.concurrent(smb, dict(rx_inner_pc_ns=[90, 799]), web)

    def test_short_tcp_info(self):
        def enc(n):
            return base64.b64encode(bytes(100)+n.to_bytes(4, 'little')).decode()
        out = s.peer_info([enc(4), enc(7)])
        self.assertEqual(out['total_retrans'], 3)
        self.assertIsNone(out['rcv_ooopack'])
        self.assertIsNone(s.peer_info([enc(4), None])['total_retrans'])

    def test_cpu(self):
        out = s.cpu([0]*8, [30, 0, 20, 33, 7, 0, 10, 0], 100)
        self.assertEqual(out['busy_fraction'], .6)
        self.assertEqual(out['softirq_ms'], 100)
        with self.assertRaises(ValueError):
            s.cpu([5]*8, [5, 6, 9, 6, 3, 5, 5, 5], 100)
