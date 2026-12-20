"""Public inputs, private-input stand-ins and negative tests for K5."""
from pathlib import Path
import tempfile
import unittest

import k5_cases as cases
import k5_rx
import k5_export as k


class Reduction(unittest.TestCase):
    def test_sockets(self):
        def sample(t, token, value):
            data = {field: value for field in k.TCP}
            sockets = {token: data} if token else {}
            return {'smb': {'nas_us': t, 'sockets': sockets}}

        first = sample(10, 'private', 5)
        for last, reason in ((sample(20, 'other', 15), 'socket_replaced'),
                             (sample(20, 'private', 4), 'counter_regression'),
                             (sample(20, None, 15), 'no_pair')):
            got = k.socket_delta([first, last], 'smb')
            self.assertEqual(got['reason'], reason)
            self.assertTrue(set(got).isdisjoint(k.TCP))
            self.assertNotIn(b'private', k.encode(got))
        good = sample(20, 'private', 15)
        pair = k.socket_delta([first, good], 'smb')
        self.assertEqual(pair['bytes_retrans'], 10)
        self.assertEqual(pair['elapsed_ns'], 10000)
        self.assertNotIn(b'private', k.encode(pair))
        with self.assertRaises(ValueError):
            k.socket_delta([first, first], 'smb')

    def test_cpu(self):
        def snapshot(t):
            port = dict.fromkeys(('irq good_frames_sent c0_napi_polls c0_napi_complete_calls '
                                  'c0_tx_reclaimed c0_rx_processed c0_rx_refilled '
                                  'c0_rx_refill_failed rx_discard rx_overrun').split(), t)
            port.update(c0_irq_snapshots=0, private='private')
            return dict(coherent=True, uptime=t, uptime_end=t + .02, clk_tck=100,
                        port_eth0=port, sync_action='idle', cpu=[t] * 8)

        result = k.counters(snapshot(1), snapshot(2))
        self.assertEqual(result['cpu_ns'], 50_000_000)
        self.assertEqual(result['softirq_ns'], 10_000_000)
        self.assertEqual(result['counter_start_ns'], 1_010_000_000)
        self.assertNotIn(b'private', k.encode(result))
        with self.assertRaises(ValueError):
            k.counters(snapshot(2), snapshot(1))

    def test_historical_counts(self):
        rows = list(k.historical())
        self.assertEqual(len(rows), 42)
        self.assertEqual(sum(len(w['tcp']) for w in rows), 84)
        self.assertEqual(sum(w['dashboard_count'] for w in rows), 840)
        self.assertTrue(all('start_ns' not in w for w in rows))


class NewCases(unittest.TestCase):
    def test_deadline(self):
        smb = dict(digest_match=True, delivered_bytes=8, local_bytes=10, status='bench_cutoff',
                   first_progress_s=1, max_between_progress_s=None, terminal_s=3)
        phase = dict(smb=smb, start=1.5, end=5.6, seconds=4, status='observed',
                     smb_bytes=8, nfs_bytes=0)
        case = dict(mode='smb-only')
        row = cases.application(phase, case, None)
        self.assertEqual(row['elapsed_ns'], 4*k.NS)
        self.assertEqual(row['end_ns'], 5_600_000_000)
        self.assertEqual(row['smb_post_cutoff_bytes'], 2)
        self.assertEqual(row['smb_verified_bytes'], 8)
        self.assertEqual(row['smb_pause_ns'], 3*k.NS)
        self.assertIsNone(cases.stop_reason(row))
        smb.update(status='protocol_timeout')
        self.assertEqual(cases.stop_reason(cases.application(phase, case, None)), 'protocol_timeout')
        smb.update(digest_match=None)
        phase.update(status='interrupted')
        row = cases.application(phase, case, None)
        self.assertIsNone(row['coverage_ns'])
        self.assertIsNone(row['integrity'])
        self.assertEqual(cases.stop_reason(row), 'protocol_timeout')
        smb.update(digest_match=False)
        self.assertEqual(cases.stop_reason(cases.application(phase, case, None)), 'integrity')

        smb.update(digest_match=True, status='integrity_error', local_bytes=6)
        row = cases.application(phase, case, None)
        self.assertFalse(row['integrity'])
        self.assertEqual(row['smb_verified_bytes'], 6)

    def test_dashboard(self):
        rows = [dict(start_s=i, ms=value) for i, value in enumerate([8, None, 1, 4, 9])]
        reduced = cases.dashboard(rows, 1, 4)
        self.assertEqual(reduced, dict(dashboard_count=2, dashboard_errors=1,
                                       dashboard_p95_ns=4_000_000, dashboard_p99_ns=4_000_000))

    def test_interruption(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            case = dict(sequence=1, kernel_notes_sha256=k.C2_NOTES, rx_usec=250, tx_usec=0,
                        nfs_offer=None, pair=None, replica=None, read_max_bytes=8*k.MIB,
                        mode='smb-only', ignored='private')
            (directory / 'case.json').write_bytes(k.encode(case))
            with self.assertRaises(ValueError):
                cases.record(directory, 1)
            unknown = cases.record(directory, 1, 'cause_unavailable')
            self.assertEqual(unknown['status'], 'incomplete')
            self.assertEqual(unknown['stop_reason'], 'cause_unavailable')
            rec = cases.record(directory, 1, 'irq_limit')
            rows = k.physical([rec])
            self.assertNotIn(b'private', k.encode(rows))
            window = rows['windows'][0]
            self.assertEqual(window['percentile_method'], 'nearest_rank')
            with self.assertRaisesRegex(ValueError, 'dashboard method'):
                k.validate_window(dict(window, percentile_method='unknown'), acquired=True)
            self.assertEqual(window['nfs_offer_Bps'], 0)
            self.assertEqual(window['status'], 'guard_stop')
            self.assertEqual(window['stop_reason'], 'irq_limit')
            self.assertIsNone(window['start_ns'])
            self.assertIsNone(window['cpu_ns'])
            k.write(directory / 'batch', k.bench_manifest('pause-01', k.ETH), rows)


class Snapshots(unittest.TestCase):
    def test_frozen_plan(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            meta = dict(block='pause', irq_vector=30, plan=cases.HOLDOUT,
                        kernel_notes_sha256=k.C2_NOTES)
            (directory / 'run.json').write_bytes(k.encode(meta))
            with self.assertRaises(ValueError):
                cases.check_run('validation-01', directory)
            meta.update(block='validation', plan=cases.HOLDOUT[::-1])
            (directory / 'run.json').write_bytes(k.encode(meta))
            with self.assertRaises(ValueError):
                cases.check_run('validation-01', directory)
            meta.update(plan=cases.HOLDOUT)
            (directory / 'run.json').write_bytes(k.encode(meta))
            self.assertEqual(len(cases.check_run('validation-01', directory)), 4)

    def test_preflight(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            phase = dict(mode='rx', status='preflight_failed', cleanup_verified=True,
                         stop_reason='endpoint_ssh_exit_255_before_transfer',
                         start_ns=None, end_ns=None, before=None, after=None,
                         rx_bytes=None, tx_bytes=None, digest_verified=None)
            (directory / 'preflight.json').write_bytes(k.encode(phase))
            sample = dict(sample=1, host_send_s=1, client_s=2, ignored='private')
            (directory / 'health.json').write_bytes(k.encode(dict(rows=[sample], rc=0)))
            (directory / 'irq-guard.json').write_bytes(k.encode([dict(sample, irq=10)]))
            data = k.physical([k5_rx.preflight(directory)])
            self.assertNotIn(b'private', k.encode(data))
            row = data['windows'][0]
            self.assertEqual(row['status'], 'precondition_failed')
            self.assertEqual(row['markers'][0]['irq_30'], 10)
            self.assertEqual(row['missing_reason']['start_ns'], 'not_started')
            self.assertIsNone(row['application_rx_bytes'])
            k.write(directory / 'batch', k.bench_manifest('rx-01', k.ETH), data)

    def test_ssh(self):
        src = dict(mode='bidir', planned_rx_bytes=10, planned_tx_bytes=10,
                   status='incomplete', start_ns=100, ignored='private',
                   dashboard=[{'ms': 1}, {'error': 'private'}, {'ms': 4}])
        with self.assertRaises(ValueError):
            k5_rx.transfer(src, [])
        row = k5_rx.transfer(src, [], 'guard_stop')
        data = k.physical([row])
        w = data['windows'][0]
        self.assertNotIn(b'private', k.encode(data))
        self.assertEqual(w['application_protocol'], 'ssh')
        self.assertEqual(w['dashboard_median_ns'], 2_500_000)
        self.assertEqual(w['dashboard_max_ns'], 4_000_000)
        self.assertEqual(w['dashboard_errors'], 1)
        self.assertIsNone(w['dashboard_p99_ns'])
        self.assertIsNone(w['smb_bytes'])
        self.assertIsNone(w['nfs_bytes'])
        self.assertEqual(w['missing_reason']['smb_bytes'], 'not_applicable')
        with tempfile.TemporaryDirectory() as tmp:
            k.write(Path(tmp) / 'rx', k.bench_manifest('rx-01', k.ETH), data)
            w['smb_bytes'] = 1
            with self.assertRaises(ValueError):
                k.write(Path(tmp) / 'bad', k.bench_manifest('rx-01', k.ETH), data)

    def test_published_sessions(self):
        prior_ends = {}
        for profile in ('pause-02', 'threshold-01', 'threshold-replicate-01', 'rx-01',
                        'validation-01'):
            m, tables = k.validate(k.EVIDENCE / 'k5-exchange' / profile)
            self.assertFalse(m['fit_allowed'])
            self.assertEqual(m['validation_only'], profile == 'validation-01')
            for w in tables['windows']:
                for first, last in (('start_ns', 'end_ns'), ('counter_start_ns', 'counter_end_ns'),
                                    ('eth_first_uptime_ns', 'eth_last_uptime_ns')):
                    if w[first] is not None:
                        self.assertGreaterEqual(w[first], prior_ends.get(last, 0))
                    if w[last] is not None:
                        prior_ends[last] = w[last]
        actual = [[w['read_actual_bytes'], (w['nfs_offer_Bps'] or 0) // k.MIB,
                   w['replica'], w['useful_ns'] // k.NS] for w in tables['windows']]
        self.assertEqual(actual, cases.HOLDOUT)

    def test_revision(self):
        packages = k.EVIDENCE / 'k5-exchange'
        _, old = k.validate(packages / 'pause-01')
        m, new = k.validate(packages / 'pause-02')
        self.assertEqual(m['supersedes'], 'pause-01')
        self.assertEqual(old['tcp'], new['tcp'])
        for original, revised in zip(old['windows'], new['windows'], strict=True):
            self.assertEqual(original, {key: revised[key] for key in original})
        self.assertEqual(new['windows'][2]['initial']['cache']['nfs']['resident'], 399)

    def test_snapshot_reject(self):
        _, data = k.read(k.EVIDENCE / 'k5-exchange/pause-02')
        raw = k.encode(data['windows'][0])
        for change in (
                lambda w: w['before']['irq'].update({'37': 0}),
                lambda w: w['before']['storage'][1].update(controller_id='soc_kirkwood'),
                lambda w: w['after']['cpu_ticks'].__setitem__(0, 0),
                lambda w: w['after']['ethernet'].update(c0_napi_polls=1),
                lambda w: w['initial']['cache']['smb'].update(inode=1),
                lambda w: w['markers'][0].update(marker='private'),
                lambda w: w['markers'][2].update(client_ns=0)):
            row = k.decode(raw)
            change(row)
            with self.assertRaises(ValueError):
                k.validate_window(row, True, True)

    def test_start_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            case = dict(sequence=1, kernel_notes_sha256=k.C2_NOTES, rx_usec=250, tx_usec=0,
                        nfs_offer=8, pair=1, replica=1, read_max_bytes=8*k.MIB,
                        mode='mixed', seconds=60)
            (directory / 'case.json').write_bytes(k.encode(case))
            event = dict(marker='begin', client_s=2, ignored='private')
            (directory / 'events.jsonl').write_bytes(k.encode(event))
            phase = dict(before=dict(irq={'storage': 20}, members=[dict(name='private')]))
            (directory / 'phases.jsonl').write_bytes(k.encode(phase))
            record = cases.record(directory, 3, 'timeout', extended=True)
            data = k.physical([record])
            self.assertNotIn(b'private', k.encode(data))
            w = data['windows'][0]
            self.assertEqual(w['start_ns'], 2*k.NS)
            self.assertIsNone(w['end_ns'])
            self.assertIsNone(w['after'])
            self.assertEqual(w['before']['irq']['35'], 20)
            self.assertIsNone(w['irq'])
            m = k.bench_manifest('validation-01', k.ETH)
            self.assertTrue(m['validation_only'])
            self.assertFalse(m['fit_allowed'])
            k.write(directory / 'batch', m, data)


class Batch(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / 'batch'

    def test_synthetic(self):
        k.write(self.path, *k.synthetic())
        m, rows = k.validate(self.path)
        self.assertEqual(m['source_kind'], 'modeled')
        self.assertEqual(len(rows['poll']), 8)
        self.assertIsNone(rows['poll'][0]['exit_ns'])
        self.assertEqual(rows['poll'][1]['complete_result'], False)
        self.assertIsNotNone(rows['poll'][1]['rearm_ns'])
        with self.assertRaises(ValueError):
            k.write(self.path, *k.synthetic())
        (self.path / 'tcp.jsonl').write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError, 'digest'):
            k.validate(self.path)

    def test_historical(self):
        k.write(self.path, k.manifest('historical-01', k.ETH), k.physical(k.historical()))
        m, rows = k.validate(self.path)
        self.assertEqual(m['source_kind'], 'physical')
        self.assertNotIn('poll', rows)
        self.assertEqual(len(rows['tcp']), 84)
        self.assertTrue(all(w['start_ns'] is w['cpu_ns'] is w['provider'] is None
                            for w in rows['windows']))
        self.assertEqual(rows['windows'][1]['missing_reason']['nfs_offer_Bps'], 'uncapped')
        (self.path / 'private.txt').touch()
        with self.assertRaises(ValueError):
            k.validate(self.path)

    def test_reject(self):
        changes = (
            lambda w, t: w.update(cookie=1),
            lambda w, t: w.update(irq={'private': 1}),
            lambda w, t: w.update(start_ns=10, end_ns=2),
            lambda w, t: w.update(status='timeout'),
            lambda w, t: w.update(provider='unknown'),
            lambda w, t: w.update(read_actual_bytes=9*k.MIB),
            lambda w, t: w['storage'][0].update(controller_id='soc_kirkwood'),
            lambda w, t: w['missing_reason'].update(provider='private'),
            lambda w, t: t.update(continuous=False),
            lambda w, t: t.update(window_id='w4'),
            lambda w, t: t.update(flow_id='private'),
        )
        for change in changes:
            rows = k.physical([next(k.historical())])
            change(rows['windows'][0], rows['tcp'][0])
            with self.assertRaises(ValueError):
                k.write(self.path, k.manifest('historical-01', k.ETH), rows)
            self.assertFalse(self.path.exists())
        with self.assertRaises(ValueError):
            k.decode(b'{"a":1,"a":2}')


if __name__ == '__main__':
    unittest.main()
