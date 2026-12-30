# SPDX-License-Identifier: GPL-3.0-or-later
"""Reproduce the two quiet cycles, exercise native outcome and censoring."""
import json
from hashlib import sha256
import unittest

import idle_report as report
from test_idle import ROOT, Cycle, pack


def example(profile='native', *, rows=None):
    raw = pack(Cycle().run(profile) if rows is None else rows)
    t = report.family.physical.sanitize(raw, {'supervise': ROOT})
    return dict(profile=profile, traces=[t])


def native(data, **kw):
    m = dict(start_ns=210, stop_ns=410, reason='ok', mask=31, fallback=0, rc=0)
    m.update(kw)
    return dict(profile='native', traces=[dict(sha256=data['traces'][0]['sha256'], cycles=[m])])


def single(data, witness=None):
    cycle, = report.replay(data, witness)['traces'][0]['cycles']
    return cycle


class QuietReport(unittest.TestCase):
    def test_reference(self):
        raw = report.PUBLIC.read_bytes()
        self.assertEqual(sha256(raw).hexdigest(), report.REF_SHA)
        first, second = report.replay(json.loads(raw))['traces']
        for trace, body, tail, cost in ((first, 423433175, 4284390, 93137245),
                                        (second, 427213785, 4324545, 94399050)):
            c, = trace['cycles']
            self.assertEqual(c['outcome'], 'shape_only')
            self.assertEqual(c['children'], 70)
            self.assertEqual(c['total']['body']['residual_ns'], body)
            self.assertEqual(c['total']['with_tail']['residual_ns'], body + tail)
            self.assertEqual(sum(m['with_tail']['residual_ns'] for m in c['members']), body + tail)
            self.assertEqual(sum(b['with_tail']['residual_ns'] for b in c['branches'].values()),
                             body + tail)
            f = c['focus']
            self.assertEqual(f['id_u_mkdir_flock']['body']['residual_ns'], cost)
            self.assertEqual(f['timeout_fork']['tail']['residual_ns'], 0)
            self.assertEqual(f['watchdog']['tail']['residual_ns'], tail)
            self.assertEqual(f['watchdog']['ids'], [8, 15, 26, 36, 43])
            self.assertEqual(f['https_port']['ids'], list(range(60, 66)))
            self.assertEqual(f['address']['ids'], [48, 49, 53, 54, 55])
            self.assertEqual(f['timer_setup']['ids'], [70])

    def test_ordered_variants(self):
        for profile in report.fixture.PROFILES:
            data = example(profile)
            c = single(data)
            self.assertEqual(c['outcome'], 'shape_only')
            self.assertEqual(c['children'], len(report.fixture.expected(profile))-1)
            if profile == 'combined':
                self.assertEqual(c['children'], 54)
                self.assertEqual(len(c['focus']['address']['ids']), 3)
                self.assertEqual(c['focus']['mkdir']['ids'], [])
            with self.assertRaises(ValueError):
                single(data, native(data))

    def test_missing_last_exit(self):
        data = example('ref', rows=Cycle().run(deferred=8)[:-1])
        c = single(data)
        self.assertIsNone(c['total']['with_tail'])
        self.assertEqual(c['total']['missing'], [8])
        self.assertIsNone(c['members'][8]['tail'])
        self.assertIsNone(c['branches']['smb']['tail'])
        self.assertIsNotNone(c['branches']['nfs']['tail'])

    def test_truncated_body(self):
        data = example('ref', rows=Cycle().run()[:-2])
        self.assertEqual(report.replay(data)['traces'][0]['cycles'], [])

    def test_native(self):
        d = example()
        self.assertEqual(single(d)['outcome'], 'missing_marker')
        self.assertEqual(single(d, native(d))['outcome'], 'confirmed_noop')
        for change in (dict(reason='busy'), dict(reason='changed'), dict(mask=30),
                       dict(fallback=1), dict(rc=1)):
            self.assertEqual(single(d, native(d, **change))['outcome'], 'rejected_marker')
        for change in (dict(start_ns=199), dict(stop_ns=500), dict(stop_ns=350)):
            self.assertEqual(single(d, native(d, **change))['outcome'], 'misaligned_marker')

    def test_ambiguity(self):
        d = example()
        w = native(d)
        markers = w['traces'][0]['cycles']
        markers.append(dict(markers[0], start_ns=420, stop_ns=490))
        self.assertEqual(single(d, w)['outcome'], 'ambiguous_marker')
        markers[1]['start_ns'] = 410
        with self.assertRaises(ValueError):
            single(d, w)

    def test_invalid(self):
        d = example()
        for change in (dict(mask=True), dict(rc=False), dict(start_ns=411), dict(reason='unknown')):
            with self.assertRaises(ValueError):
                single(d, native(d, **change))
        w = native(d)
        w['traces'][0]['sha256'] = '0'*64
        with self.assertRaises(ValueError):
            single(d, w)
        with self.assertRaises(ValueError):
            report.unique([('rc', 0), ('rc', 1)])
        d['traces'][0]['tasks']['lcd'] = d['traces'][0]['tasks']['supervise']
        with self.assertRaises(ValueError):
            single(d)


if __name__ == '__main__':
    unittest.main()
