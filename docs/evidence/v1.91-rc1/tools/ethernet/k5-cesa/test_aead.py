"""Diagnostic scope, physical and synthetic AEAD records and interrupted GETs."""
import unittest

import aead as a


class Diagnostic(unittest.TestCase):
    def setUp(self):
        sizes = [57] + [a.FULL]*136 + [a.TAIL]
        self.sample = a.parse(b''.join(
            f'{10*i+1},{10*i+8},{8 if i else 0},{size},2,0\n'.encode() for i, size in enumerate(sizes)))
        self.evidence = {'server_control_bytes_histogram': {'57': 1}}

    def test_actual_diagnostic(self):
        rows = a.validate(a.timed.PROBE.parent / a.BATCH)['windows']
        self.assertEqual(len(rows), 8)
        observed = [w['cesa_trial']['aead'] for w in rows if w['cesa_trial']['observer_enabled']]
        self.assertEqual(len(observed), 4)
        self.assertEqual(sum(r['combined']['calls'] for r in observed), 548)
        self.assertEqual(sum(r['excluded_controls'] for r in observed), 242)
        for w in rows:
            x = w['cesa_trial']
            self.assertEqual(w['end_ns'] - w['start_ns'], x['client_wall_ns'])
            self.assertIsNone(w['useful_ns'])
            self.assertIsNone(w['coverage_ns'])
            self.assertIsNone(w['worker_cpu_ns'])
            self.assertEqual(w['smb_verified_bytes'], 16*a.k.MIB)
            self.assertEqual(w['cpu_ns'], x['system']['nas_busy_ticks']*10_000_000)
            if not x['observer_enabled']:
                self.assertIsNone(x['aead'])

    def test_scopes(self):
        result = a.timing(self.sample, self.evidence)
        self.assertEqual(result['excluded_controls'], 1)
        self.assertEqual(result['full']['calls'], 136)
        self.assertEqual(result['residue']['message_bytes'], 65616)
        self.assertEqual(result['combined']['thread_cpu_ns'], 137*8)
        self.assertEqual(result['combined']['cpu_gt_wall_calls'], 137)
        self.assertEqual(result['combined']['wall_ns'], 137*7)

    def test_bad_trace(self):
        for bad in (self.sample[:-1], self.sample[1:], self.sample[::-1],
                    [dict(self.sample[0], pid=0)] + self.sample[1:]):
            with self.assertRaises(ValueError):
                a.timing(bad, self.evidence)
        for malformed in (b'1,3,2,7,2,1\n', b'1,3,2,7,2,0', b'1,2,3,4,5,n\n'):
            with self.assertRaises(ValueError):
                a.timing(a.parse(malformed), self.evidence)

    def test_interruption(self):
        row = a.diagnostic(1, a.plan()[0], [], 'interrupted', None, None, None, None, 111, None)
        self.assertEqual(row['status'], 'incomplete')
        self.assertEqual(row['start_ns'], 111)
        self.assertIsNone(row['end_ns'])
        for key in ('provider', 'coverage_ns', 'useful_ns', 'smb_bytes', 'integrity', 'cpu_ns'):
            self.assertIsNone(row[key])

    def test_system_ticks(self):
        first = dict(uptime_ms=2000, hz=100, ticks=[5]*8)
        last = dict(uptime_ms=2100, hz=100, ticks=[6,5,7,20,8,6,6,5])
        system = a.counters(first, last)
        self.assertEqual((system['nas_busy_ticks'], system['nas_softirq_ticks']), (5, 1))
        with self.assertRaises(ValueError):
            a.counters(first, dict(last, ticks=[4]*8))


if __name__ == '__main__':
    unittest.main()
