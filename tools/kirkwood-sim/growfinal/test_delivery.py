# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline review without private images or guest tools."""
import hashlib
import json
import unittest
from align01.admission.capture import EVIDENCE
from .delivery import matrix
from .reduce import check, WATCH
from .variants import MODES

DATA = EVIDENCE / 'grow-final-01/v1'


def load(name):
    return json.loads((DATA / (name + '.json')).read_bytes())


class Delivery(unittest.TestCase):
    def test_published(self):
        for line in (DATA / 'SHA256SUMS.txt').read_text().splitlines():
            pin, path = line.split()
            self.assertEqual(hashlib.sha256((DATA / path).read_bytes()).hexdigest(), pin)
        expected = load('matrix')
        linked = expected['linked']
        self.assertEqual(json.loads(json.dumps(matrix(load, linked))), expected)
        for ext in ('.zImage', '.o', '.modules'):
            self.assertEqual(linked['return'+ext], linked['G512'+ext])
        self.assertEqual(len({linked[m+'.modules'][0] for m in MODES}), 1)

    def test_guests(self):
        for mode, sample in load('guest')['modes'].items():
            rows = sample['test1']['rows']
            check(rows, mode)
            self.assertEqual(set(sample['record']['rows']), set(WATCH))
            for suite in ('large', 'record'):
                for row in sample[suite]['rows'].values():
                    self.assertEqual(row['elapsed_ns'], sum(row['gap_ns']))
                    if 'rpc' in row:
                        n, tx, recv = row['rpc']
                        self.assertEqual(n, tx)
                        self.assertEqual(recv - 128*n, row['bytes'])
            for k, bad in [('edge 14', [4128, 4288]), ('perm 3', [4192]),
                           ('perm 1', [] if mode.endswith('-R') else [4192])]:
                with self.assertRaises(ValueError):
                    check(rows | {k: rows[k] | {'grants': bad}}, mode)
