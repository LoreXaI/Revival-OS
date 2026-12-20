"""Public observations, mutation tests and synthetic coverage boundaries."""
from copy import deepcopy
import unittest

import timed as t


class Timed(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = t.validate(t.PROBE.parent / t.BATCHES[9])
        cls.proofs = t.references()

    def test_inventory(self):
        rows = self.data['windows']
        self.assertEqual(len(rows), 5)
        self.assertEqual([r['status'] for r in rows], ['success']*4 + ['guard_stop'])
        self.assertEqual([r['status'] for r in t.inventory(9, rows)[5:]], ['not_started']*16)
        self.assertEqual({i for s in (10, 11) for i, _ in t.schedule(s)}, set(range(5, 22)))
        self.assertEqual(len(t.schedule(10)), 8)
        self.assertEqual(len(t.schedule(11)), 9)
        self.assertEqual(rows[0]['pair_id'], rows[1]['pair_id'])
        self.assertNotEqual(rows[0]['pair_id'], rows[2]['pair_id'])
        self.assertEqual([len(x['cesa_trial']['worker']['records']) for x in rows], [58]*4 + [12])
        self.assertTrue(all(w['worker_cpu_ns'] is None for w in rows))

    def test_guard_stop(self):
        row = self.data['windows'][-1]
        x = row['cesa_trial']
        read = x['read_observation']
        self.assertEqual([read[k] for k in ('submit', 'recv_ok', 'callback_bytes', 'minimum_recv_offset',
                                           'pending', 'sink', 'sink_bytes')], [137,46,5652480,8478720,91,0,0])
        self.assertEqual((row['smb_bytes'], row['nfs_bytes']), (0, 114294784))
        self.assertEqual(row['stop_reason'], 'heartbeat_expired')
        self.assertTrue(all(row[k] is None for k in ('integrity', 'provider', 'after', 'irq', 'coverage_ns')))
        marker = [m for m in row['markers'] if m['marker'] == 'guard-health'][-1]
        self.assertEqual(marker['sample'], 4)
        self.assertEqual(marker['client_ns'] - marker['send_ns'], 6642486740)
        self.assertEqual(marker['client_ns'] - row['start_ns'], 7162362930)

    def test_uncapped(self):
        data = t.validate(t.PROBE.parent / t.BATCHES[11])
        self.assertEqual(len(data['tcp']), 18)
        rows = data['windows']
        self.assertEqual(len(rows), 9)
        self.assertEqual([w['cesa_trial']['attempt'] for w in rows], [2]+[1]*8)
        self.assertEqual([i for i, w in enumerate(rows, 1) if w['status'] == 'timeout'], [3,5,6,9])
        for w in rows:
            self.assertIsNone(w['nfs_offer_Bps'])
            self.assertTrue(w['integrity'])
            self.assertEqual(w['smb_verified_bytes'], w['smb_bytes'])
            self.assertEqual(w['coverage_ns'], 60*t.k.NS)
            if w['status'] == 'timeout':
                self.assertEqual(w['stop_reason'], 'protocol_timeout')
                failure, end = w['cesa_trial']['read_observation']['failures']
                self.assertEqual((failure['event'], end['event']), ('recv', 'end'))
                self.assertEqual(failure['offset'], w['smb_verified_bytes'])
                self.assertLess(failure['end_ns'], w['end_ns'])

    def test_failed_callback(self):
        row = dict(start_ns=0, useful_ns=99, read_max_bytes=122880, pending_requests=1,
                   smb_status='protocol_timeout', status='timeout')
        event = dict(event='recv', request=2, offset=122880, status=0xc00000b5, start_ns=34, end_ns=36)
        read = dict(first_event_ns=15, last_event_ns=36, submit=3, recv_ok=1, callback_bytes=122880,
                    minimum_recv_offset=0, pending=1, sink=1, sink_bytes=122880, first_recv_ns=26,
                    failures=[event])
        self.assertEqual(t.read_events.observation(read, row)['pending'], 1)
        with self.assertRaises(ValueError):
            t.read_events.observation(dict(read, failures=[]), row)
        with self.assertRaises(ValueError):
            t.read_events.observation(read, dict(row, status='success'))

    def test_invalid(self):
        for change in (
                lambda r: r.update(provider='cesa'),
                lambda r: r.update(worker_cpu_ns=1),
                lambda r: r['cesa_trial']['worker']['records'][0]['tasks'][0].update(pid=0),
                lambda r: r['cesa_trial']['worker']['adjacent'][0].update(matched=[]),
                lambda r: r['cesa_trial']['worker'].update(child_cpu_ns=0),
                lambda r: r['cesa_trial']['intersections'][0].update(irq37_delta=0),
                lambda r: r['cesa_trial']['provider_evidence'].update(full_size_fallbacks=1),
                lambda r: r['cesa_trial']['read_observation'].update(pending=0)):
            w = deepcopy(self.data['windows'][1])
            change(w)
            with self.assertRaises(ValueError):
                t.check_row(w, self.data['tcp'][1:2], 9, 2, self.proofs)

    def test_no_interpolation(self):
        data = deepcopy(self.data['windows'][0]['cesa_trial']['worker']['records'][:3])
        flows = [dict(flow_id='f1', start_ns=data[0]['begin_ns']+1, end_ns=data[2]['end_ns']-1)]
        self.assertIsNone(t.workers.intersections(data, flows)[0]['child_cpu_ns'])
        flows[0].update(start_ns=data[0]['begin_ns'], end_ns=data[2]['end_ns'])
        child = data[1]['tasks'][1]
        child['stime'] = None
        child['missing_reason']['stime'] = 'not_observed'
        self.assertIsNone(t.workers.intersections(data, flows)[0]['child_cpu_ns'])
        self.assertIsNone(t.workers.summarize(data, {})['child_cpu_ns'])


if __name__ == '__main__':
    unittest.main()
