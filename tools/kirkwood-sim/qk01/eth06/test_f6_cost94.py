# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise the fixed contrasts with simulated sysfs pages only."""
from hashlib import sha256
import unittest
from unittest.mock import patch

from . import f6_cost94 as turn
from .test_f6_cost92 import sample


def fixture(change_ops=False):
    cases = []
    gen = 0
    with patch.object(turn.cost, 'observation', lambda raw, **kw: raw):
        for profile, modes in turn.LAYOUT.items():
            for mode in modes:
                pos = len(cases) + 1
                pages = []
                if mode:
                    gen += 1
                    for j, p in enumerate(profile.split('/')):
                        raw = sample(gen, p != '000', side=('tx', 'rx')[j], mode=mode,
                                     ops=27 if change_ops and pos == 11 and j else 32)
                        raw = raw.replace(b'cache91-v1 2 ', f'cache91-v1 {2+j} '.encode())
                        pages.append(dict(text=raw.decode('ascii'), sha256=sha256(raw).hexdigest()))
                cases.append(dict(position=pos, mode=mode, profile=profile,
                                  status='complete', pages=pages))
    return dict(phase='fixture', id='example', scenario='GE0-TX-GE1-RX-16MiB-2MiBps',
                fit_allowed=False, indices=[2, 3], boot='synthetic', orion_hz=200000000,
                windows=cases)


class Series(unittest.TestCase):
    def test_strata(self):
        report = turn.contrasts(fixture())
        self.assertEqual(len(report['timings']), 54)
        self.assertEqual(len(report['clocks']), 12)
        self.assertEqual(len(report['sensitivity']), 10)
        self.assertIsNone(report['regression'])
        self.assertFalse(any(c['control']['spread_ns'] is not None for c in report['clocks']))
        self.assertEqual([x['contrast'].get('saving_ns_per_op') for x in report['pairs']],
                         [45, None, 45, None, 65, None, 65, None])

    def test_missing_native_clock(self):
        out = turn.contrasts(dict(fixture(), orion_hz=None))
        self.assertEqual([x['mode'] for x in out['clocks'] if x['control']], [5, 5, 6, 6])
        self.assertFalse(any(x['contrast']['available'] for x in out['pairs']))
        self.assertEqual(len(out['timings']), 54)

    def test_unequal_operations(self):
        rows = turn.contrasts(fixture(change_ops=True))['pairs']
        self.assertFalse(rows[-2]['contrast']['available'])
        self.assertEqual(rows[-2]['contrast']['reason'], 'unequal or empty exposure')
        self.assertTrue(rows[4]['contrast']['available'])

    def test_reject_drift(self):
        for change in ('order', 'phase', 'port', 'sha', 'armed', 'incomplete', 'status', 'policy'):
            with self.subTest(change=change), self.assertRaises(ValueError):
                data = fixture()
                w = data['windows']
                if change == 'order':
                    w[0], w[1] = w[1], w[0]
                elif change == 'phase':
                    data['phase'] = 'validation'
                elif change == 'port':
                    w[1]['pages'].reverse()
                elif change == 'sha':
                    w[1]['pages'][0]['text'] += ' '
                elif change == 'armed':
                    w[0]['pages'] = w[1]['pages']
                elif change == 'incomplete':
                    w.pop()
                elif change == 'status':
                    w[1]['status'] = 'excluded'
                else:
                    w[1]['profile'] = '100/010'
                turn.contrasts(data)
