"""Independent checks for the r4 counter replay. No hardware needed."""
import json
import unittest

from replay import HERE, delta, extract_window, replay


class R4(unittest.TestCase):
    def setUp(self):
        self.rows = json.loads((HERE / 'r4-deltas.json').read_text())

    def test_denominators(self):
        results = replay(self.rows)
        row = results[13]
        self.assertEqual((row['variant'], row['window']), ('B', 4))
        self.assertAlmostEqual(row['storage_irq_s'], 7067/31.25, places=5)
        self.assertAlmostEqual(row['irq_per_rw'], 7067/7072, places=5)
        self.assertAlmostEqual(row['member_MiB_s'], 2360800/2048/31.25, places=5)
        self.assertAlmostEqual(results[0]['irq_per_rw'], 1975/(1961+14), places=5)
        self.assertEqual(sum(r['samples'] for r in self.rows), 38)

    def test_missing_window(self):
        with self.assertRaises(ValueError):
            replay(self.rows[:-1])

    def test_mismatched_label_or_reference(self):
        for k, v in [('load', 'idle-nfs8'), ('check_kib', 1), ('softirq_ticks', 1)]:
            with self.subTest(k=k), self.assertRaises(ValueError):
                replay(self.rows[:-1] + [dict(self.rows[-1], **{k: v})])

    def test_missing_or_reset_counter(self):
        for end in (None, False, 0):
            with self.subTest(end=end), self.assertRaises(ValueError):
                delta(1, end)

    def test_snapshots(self):
        phase = dict(action_start='idle', action_end='idle', uptime_start=0,
                     uptime_end=40, name='A', seconds=40, integrity_ok=True, trial=1)

        def sample(t):
            return dict(coherent=True, uptime=t, uptime_end=t + .1,
                        sync_action='idle', degraded=0, mismatch_cnt=0, ext4_errors=0,
                        array_diskseq=1, array_stat=[0]*17, cpu=[0]*8,
                        irq=dict(storage=t, eth=t), softirq=dict(storage=0, eth=t),
                        members=[dict(name=n, diskseq=i, state='in_sync', stat=[t]*17)
                                 for i, n in enumerate(('private0', 'private1'), 2)])

        a, b = sample(10), sample(20)
        result = extract_window('A', phase, [a, b])
        self.assertEqual(result['irq_storage'], 10)
        self.assertNotIn('private', json.dumps(result))
        for change in (dict(coherent=False), dict(sync_action='check'), dict(degraded=1),
                       dict(array_diskseq=2), dict(uptime=10.05)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                extract_window('A', phase, [a, dict(b, **change)])
        b['members'][0]['diskseq'] += 10
        with self.assertRaises(ValueError):
            extract_window('A', phase, [a, b])


if __name__ == '__main__':
    unittest.main()
