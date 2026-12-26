# SPDX-License-Identifier: GPL-3.0-or-later
import unittest
from hashlib import sha256
from .client_csv import HEADER, project
from .test_depth import fixture


def trace():
    row = fixture()
    frames = []
    def add(t, kind, **kw):
        fields = dict.fromkeys(HEADER, 0)
        fields.update(start_ns=t, end_ns=t, stat_ns=t, event=kind, **kw)
        frames.append((t, ','.join(str(fields[k]) for k in HEADER)))
    size = sum(row['lengths'])
    add(0, 'begin', length=size)
    for i, length in enumerate(row['lengths']):
        off = row['offsets'][i]
        args = dict(seq=i+1, length=length, offset=off, max_read=row['max_read'],
                    cipher_id=1, credit_pre=1, credit_post=1)
        add(row['submit'][i], 'eligible')
        add(row['submit'][i], 'submit', **args)
        add(row['recv'][i], 'recv', result=length, **args)
        add(row['sink'][i], 'sink', length=length, result=length, offset=off,
            file_bytes=off+length)
    add(row['duration_ns'], 'end', length=size, file_bytes=size, result=size)
    return ('\n'.join([','.join(HEADER)] + [s for _,s in sorted(frames)])+'\n').encode()


class ClientCSV(unittest.TestCase):
    def test_arrival(self):
        raw = trace()
        actual = project(raw, name='test', trace_sha256=sha256(raw).hexdigest(),
                         digest=fixture()['digest'])
        for key in ('submit', 'recv', 'sink'):
            self.assertEqual(actual[key], fixture()[key])

    def test_invalid(self):
        raw = trace()
        for bad in (raw[:-35], raw.replace(b',eligible,', b',blocked,', 1),
                    raw.replace(b',recv,1,', b',recv,2,', 1),
                    raw.replace(b',sink,', b',recv,', 1)):
            with self.assertRaises(ValueError):
                project(bad, name='test', trace_sha256=sha256(bad).hexdigest(),
                        digest=fixture()['digest'])
        with self.assertRaises(ValueError):
            project(raw, name='test', trace_sha256='0'*64, digest=fixture()['digest'])
