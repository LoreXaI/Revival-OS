# SPDX-License-Identifier: GPL-3.0-or-later
import unittest

from . import f6_protocols as p
from .f6_paths import trace_counts, SIZE


class Evidence(unittest.TestCase):
    def test_pairs(self):
        rows = p.plan()
        self.assertEqual(len(rows),480)
        self.assertEqual(len({tuple(row.values()) for row in rows}),len(rows))
        for r in rows:
            self.assertFalse(r['eligible_live'])
            self.assertEqual(r['MiB_s_per_stream'] is None,r['profile']=='free')
            if r['streams']==2:
                singles = [s for s in rows if s['streams']==1 and all(s[k]==r[k] for k in
                           ('objective','side','medium','profile','primary'))]
                self.assertEqual(len(singles),2)
                for s in singles:
                    factor = 2 if s['contrast']=='aggregate' else 1
                    self.assertEqual(s['MiB_per_stream'],factor*r['MiB_per_stream'])
                    if r['profile']=='paced':
                        self.assertEqual(s['MiB_s_per_stream'],factor*r['MiB_s_per_stream'])
        self.assertFalse(any(r['side']=='rx' and r['service'] in ('HTTP','HTTPS','DLNA')
                             for r in rows))

    def test_explicit_descriptor(self):
        raw = ['42 accept4(3,0) = 7','42 openat(AT_FDCWD,"/www/fixture.bin",O_RDONLY) = 8',
               f'42 sendfile64(7,8,0,{SIZE}) = {SIZE}','42 close(8) = 0']
        self.assertEqual(trace_counts('http',raw)['positive'],1)
        for bad in (raw[:-1],raw[1:],raw+raw,
                    [line.replace('7,8','7,4') for line in raw],
                    [line.replace(' = '+str(SIZE),' = 1') for line in raw]):
            with self.assertRaises(ValueError):
                trace_counts('http',bad)

    def test_short_evidence(self):
        m = p.inputs()['paths-88-v1/paths']
        p.check_trace(m)
        m['cases']['https']['file_io'].pop(0)
        with self.assertRaises(ValueError):
            p.check_trace(m)

    def test_previous_and_new(self):
        out = p.replay()
        self.assertEqual(len(out['objectives']),38)
        self.assertFalse(out['fit_allowed'] or out['promotion'])
        self.assertEqual(len(out['network']),36)
        for r in out['network']:
            self.assertEqual(r['slack_ns']+r['hold_ns']+r['network_ns'],p.NS//(2*r['rate']))
        for r in out['evidence']['guest_dual']:
            self.assertEqual(r['overlap_lower_ns']>0,r['mode']=='limited')
