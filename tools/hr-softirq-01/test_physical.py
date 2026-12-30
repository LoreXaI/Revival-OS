# SPDX-License-Identifier: GPL-2.0
import unittest
import zlib
import base64

import physical
import trace


def fixture():
    header = trace.HEADER.pack(0x31305950, 2, 64, 0, 3, 3, 0, 1, 2000, 1002000, 5000, 1)
    def row(t, owner, event, a, b=0):
        return trace.RECORD.pack(t, owner, 7, event, a, b, *[0]*10)
    return header+row(3000, 42, 3, 910)+row(4000, 42, 1, 42, 910)+row(4500, 910, 2, 911)


class Physical(unittest.TestCase):
    def test_map(self):
        blob = fixture()
        s = physical.sanitize(blob, {'a': 910, 'b': 911, 'c': 123})
        new = physical.restore(s)
        self.assertNotEqual(blob, new)
        self.assertEqual(s['tasks'], dict(a=2, b=3))
        rows = trace.unpack(new)[1]
        self.assertEqual(rows[1][4][:2], [1, 2])
        self.assertEqual(rows[2][1], 2)
        self.assertEqual(rows[2][4][0], 3)
        for key, val in [('abi2_zlib_b64', base64.b64encode(zlib.compress(new)+b'x')),
                         ('sha256', '0'*64)]:
            with self.assertRaises(ValueError):
                physical.restore(dict(s, **{key: val}))

    def test_frames(self):
        m = physical.counters(['cpu 1 2 3 4 5 6 7 8 9 10',
                               'softnet f 10 1', 'irq 30: 22 Edge eth0',
                               'TcpExt: TCPTimeouts TCPBacklogDrop', 'TcpExt: 7 6'])
        self.assertEqual((m['busy'], m['squeeze'], m['GE0_irq'], m['TcpExt:TCPBacklogDrop']),
                         (27, 1, 22, 6))
        for change in (dict(m, busy=25), dict(m, extra=3)):
            with self.assertRaises(ValueError):
                physical.delta(m, change)
        with self.assertRaises(ValueError):
            physical.mib(b'NIC statistics:\nrx_packets: 0\n')

    def test_eligibility(self):
        bad = {'schema': 'hr01-ge0-1', 'turns': {k: {'complete': True, 'stderr': False, 'doses': []}
                                                 for k in physical.ORIGINAL}}
        with self.assertRaisesRegex(ValueError, 'status'):
            physical.replay(bad)
        bad['turns']['ge0-01'].update(complete=False, stderr=True)
        with self.assertRaisesRegex(ValueError, 'order'):
            physical.replay(bad)
