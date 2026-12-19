import json
import unittest
from random import Random

import diag
import study
from spacing import batch


def snapshot(n):
    rows = {k: [0] * width for k, width in diag.WIDTH.items()}
    rows['enabled'] = rows['version'] = [1]
    rows['depth'][2] = rows['batch'][1] = rows['cmd'][0] = n
    for key in diag.TIMES:
        count = max(0, n - 1) if key in ('gap_ns', 'host_gap_ns') else n
        rows[key][:4] = [count, 5000 * count, 5000 if count else 0, count]
    return ''.join(k + ' ' + ' '.join(map(str, vals)) + '\n' for k, vals in rows.items())


class Tests(unittest.TestCase):
    def test_histograms(self):
        diff = diag.compare(snapshot(2), snapshot(12))
        self.assertEqual(diff['depth']['p50'], 2)
        self.assertEqual(diff['batch']['sum'], 10)
        self.assertEqual(diff['irq_ns']['p99'], '<=5000')
        self.assertEqual(diff['irq_ns']['sum_ns'], 50000)
        self.assertNotIn('p99', diag.compare(snapshot(3), snapshot(3))['irq_ns'])

    def test_invalid_snapshots(self):
        for text in [snapshot(1), snapshot(3).replace('enabled 1', 'enabled 0'),
                     snapshot(3).replace('port 0', 'port 1'), snapshot(3) + 'version 1',
                     snapshot(3).replace('batch 0 3', 'batch 3 0'),
                     snapshot(3).replace('port 0', 'port 8'),
                     snapshot(3).replace('\ngap_ns 2 10000 5000 2', '\ngap_ns 3 15000 5000 3'),
                     snapshot(3).replace('irq_ns 3', 'irq_ns 4'), snapshot(3)[:-20]]:
            with self.assertRaises(ValueError):
                diag.compare(snapshot(2), text)
        # Both snapshots are valid individually. A higher peak needs a new sample.
        start = snapshot(2).replace('irq_ns 2 10000 5000', 'irq_ns 2 8000 4000')
        end = start.replace('irq_ns 2 8000 4000', 'irq_ns 2 8000 5000')
        with self.assertRaises(ValueError):
            diag.compare(start, end)
        end = snapshot(3).replace('irq_ns 3 15000 5000', 'irq_ns 3 13000 5000')
        self.assertEqual(diag.compare(start, end)['irq_ns']['count'], 1)

    def test_model(self):
        rng = Random(1)
        for count, us in study.PROFILES.values():
            times = sorted(rng.randrange(8000) for _ in range(500))
            irqs, waits = study.simulate(times, count, us)
            self.assertEqual((irqs, sum(waits) / len(times), max(waits)), batch(times, count or 1, us))

    def test_deadline(self):
        self.assertEqual(study.simulate([1, 50, 100, 150], 2, 50), (3, [49, 0, 50, 50]))
        self.assertEqual(study.simulate([1, 2], 0, 250), (2, [0, 0]))
        self.assertEqual(study.simulate([1, 2], 2, 0), (2, [0, 0]))

    def test_physical(self):
        rows = json.loads((study.HERE.parent / 'r4-deltas.json').read_text())
        extra = json.loads((study.HERE / 'r4-extra.json').read_text())
        observed = list(study.observations(rows, extra))
        self.assertEqual(len(observed), 15)
        self.assertEqual(observed[13]['cpu_s_md_GiB'], 46.96273)
        extra[0]['irq_cesa'] = None
        with self.assertRaises(ValueError):
            list(study.observations(rows, extra))


if __name__ == '__main__':
    unittest.main()
