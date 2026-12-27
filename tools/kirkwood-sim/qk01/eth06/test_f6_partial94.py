# SPDX-License-Identifier: GPL-3.0-or-later
import unittest

from .f6_partial94 import reduce_partial
from . import f6_cost94 as turn
from .test_f6_cost94 import fixture


def interrupted():
    block = fixture()
    block['windows'][6].update(status='excluded', generation_consumed=True,
                               reason='DONE without closure', pages=[])
    return block


class Interrupted(unittest.TestCase):
    def test_gap(self):
        block = interrupted()
        report = reduce_partial(block)
        self.assertEqual(len(report['rows']), 52)
        self.assertEqual([x['mode'] for x in report['missing']], [5])
        self.assertEqual([x['generation'] for x in report['rows'][6:10]], [4, 4, 6, 6])
        self.assertEqual({x['mode'] for x in report['rows'] if x['unit'] == 'ns'}, {6})
        self.assertIsNone(report['paired_ns'])
        self.assertFalse(report['fit_allowed'])
        with self.assertRaises(ValueError):
            turn.contrasts(block)

    def test_negative(self):
        for kind in ('complete', 'gap', 'duplicate', 'phase', 'foreign', 'absent'):
            with self.subTest(kind), self.assertRaises(ValueError):
                b = interrupted()
                w = b['windows']
                if kind == 'complete':
                    b = fixture()
                elif kind == 'gap':
                    w[6]['generation_consumed'] = False
                elif kind == 'duplicate':
                    w[7]['pages'] = w[5]['pages']
                elif kind == 'phase':
                    b['phase'] = 'validation'
                elif kind == 'foreign':
                    w[6]['pages'] = w[5]['pages']
                else:
                    w.pop(6)
                reduce_partial(b)
