"""Integrity checks on the immutable anonymous probe batch."""
import tempfile
import unittest
from pathlib import Path

import preflight as p


class Probe(unittest.TestCase):
    def setUp(self):
        self.rows = p.validate(p.k.EVIDENCE / 'k5-exchange' / p.BATCH)['windows']

    def test_population(self):
        self.assertEqual([w['provider'] for w in self.rows],
                         [None, 'nettle', None, 'nettle', 'cesa', 'nettle'])
        for w in self.rows:
            self.assertTrue(all(w[k] is None for k in ('start_ns', 'end_ns', 'useful_ns',
                                                        'cpu_ns', 'irq', 'worker_cpu_ns')))
            if w['status'] != 'success':
                self.assertIsNone(w['smb_bytes'])
                self.assertIsNone(w['cesa_trial']['provider_evidence'])
        cesa, fallback = [w['cesa_trial']['provider_evidence'] for w in self.rows[-2:]]
        self.assertEqual(cesa['data_cesa_ops'], 137)
        self.assertEqual(cesa['data_cesa_message_bytes'], 16788176)
        self.assertEqual(fallback['data_shape_fallback_ops'], 128)
        self.assertGreater(fallback['control_encrypt_ops'], 0)

    def test_reject(self):
        for change in (
                lambda r: r[0].update(smb_bytes=1),
                lambda r: r[2].update(provider='nettle'),
                lambda r: r[3].update(cpu_ns=1),
                lambda r: r[4]['cesa_trial']['provider_evidence'].update(data_cesa_ops=136),
                lambda r: r[5]['guard_markers'][0].update(pid=0),
                lambda r: r.pop()):
            with tempfile.TemporaryDirectory() as work:
                rows = p.k.decode(p.k.encode(self.rows))
                change(rows)
                with self.assertRaises(ValueError):
                    p.write(Path(work) / 'batch', rows)


if __name__ == '__main__':
    unittest.main()
