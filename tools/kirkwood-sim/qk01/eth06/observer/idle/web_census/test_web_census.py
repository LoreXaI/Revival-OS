# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic fault checks independent from the private archived boot traces."""
import unittest
from web_census import EVENT, cycle, mapping, read_trace


class TraceTest(unittest.TestCase):
    def make(self, variant, fault=None):
        trace = bytearray()

        def emit(tag, pid, val=0, comm=b''):
            trace.extend(EVENT.pack(len(trace)//EVENT.size+1, val, pid, ord(tag), comm))

        emit('F', 100, 1)
        ops = mapping(variant)
        images = {0:b'qk-web'}
        # All forks in source order. Retire in reverse order except terminal sleep.
        tasks = []
        for op in ops:
            i = op['slot']
            pid = 100+i
            tasks.append(pid)
            parent = op['parent']
            emit('T' if fault=='thread' and i==1 else 'F', pid,
                 100 if fault=='parent' and i==3 else 100+parent, images[parent])
            images[i] = images[parent]
            for image in op['execs']:
                emit('E', pid, pid, image.encode())
                images[i] = image.encode()
            if i==2 and fault=='extra-exec':
                emit('E', pid, pid, b'ls')
        for pid in list(reversed(tasks[:-1])) + tasks[-1:]:
            emit('X', pid, int(pid==103 and fault=='status'))
            if pid!=101 or fault!='runtime':
                emit('S', pid, 10)
        rows, t = read_trace(trace, 100)
        return cycle(rows, ops, 0, t-1)

    def test_sizes(self):
        for variant, expected in ((False,36),(True,30)):
            self.assertEqual(self.make(variant),[10]*expected)

    def test_extra_exec(self):
        with self.assertRaisesRegex(ValueError, 'exec sequence'):
            self.make(False,'extra-exec')

    def test_reparent(self):
        with self.assertRaisesRegex(ValueError, 'parent mismatch'):
            self.make(True,'parent')

    def test_thread(self):
        with self.assertRaisesRegex(ValueError, 'unexpected thread'):
            self.make(False,'thread')

    def test_exit(self):
        with self.assertRaisesRegex(ValueError, 'exit status'):
            self.make(False,'status')

    def test_missing_runtime(self):
        with self.assertRaisesRegex(ValueError, 'missing final runtime'):
            self.make(True,'runtime')
