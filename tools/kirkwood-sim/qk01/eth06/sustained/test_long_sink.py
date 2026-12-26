# SPDX-License-Identifier: GPL-3.0-or-later
import hashlib
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from . import long_sink as s


class Sink(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.directory = Path(work.name)
        self.file = self.directory/'payload'
        self.events = []
        self.receipt = {}

    def send(self, data=b'abc', rc=0, callback=None):
        src, writer = os.pipe()
        try:
            os.write(writer, data)
        finally:
            os.close(writer)
        try:
            with patch.object(s, 'SIZE', 3), patch.object(s, 'MIB', 2), \
                 patch.object(s, 'SHA256', hashlib.sha256(b'abc').hexdigest()):
                s.receive(self.directory, src, lambda: rc, callback or
                          (lambda *a: self.events.append(a)), self.receipt)
                return s.reduce_sink(self.receipt)
        finally:
            os.close(src)

    def test_fragment_and_end(self):
        result = self.send()
        self.assertEqual(self.file.read_bytes(), b'abc')
        self.assertEqual([e[:2] for e in self.events],
                         [('APP_BEGIN',0),('PROGRESS',2),('PROGRESS',3),('TRANSFER_DONE',3)])
        self.assertLess(self.events[-2][2], self.receipt['sync_start_ns'])
        self.assertGreaterEqual(self.events[-1][2], self.receipt['closed_ns'])
        self.assertEqual(result['pipe']['received_B'],3)
        self.assertLess(result['pipe']['duration_ns'],result['destination']['duration_ns'])

    def test_truncated(self):
        with self.assertRaisesRegex(ValueError,'truncated'):
            self.send(b'ab')
        self.assertEqual(self.file.read_bytes(), b'ab')
        self.assertFalse(self.receipt['complete'])

    def test_extra_byte(self):
        with self.assertRaisesRegex(ValueError,'oversize'):
            self.send(b'abcd')
        self.assertFalse(self.receipt['complete'])

    def test_wrong_digest(self):
        with self.assertRaisesRegex(ValueError,'digest'):
            self.send(b'acb')
        self.assertEqual(self.events[-1][0],'PROGRESS')

    def test_client_failure(self):
        with self.assertRaisesRegex(ValueError,'client'):
            self.send(rc=1)
        self.assertFalse(self.receipt['complete'])

    def test_sync_failure(self):
        with patch.object(s.os,'fsync',side_effect=OSError), self.assertRaises(OSError):
            self.send()
        self.assertIsNone(self.receipt['sync_ns'])
        self.assertEqual(self.events[-1][0],'PROGRESS')

    def test_event_failure(self):
        def event(name, n, t):
            if name == 'TRANSFER_DONE':
                raise TimeoutError
        with self.assertRaises(TimeoutError):
            self.send(callback=event)
        self.assertFalse(self.receipt['complete'])

    def test_no_overwrite(self):
        self.file.write_bytes(b'old')
        with self.assertRaises(FileExistsError):
            self.send()
        self.assertEqual(self.file.read_bytes(), b'old')

    def test_private(self):
        self.directory.chmod(0o755)
        with self.assertRaisesRegex(ValueError,'private'):
            self.send()
        self.assertFalse(self.file.exists())

    def test_replaced(self):
        def event(name, n, t):
            if name=='PROGRESS' and n==3:
                self.file.rename(self.directory/'old')
                self.file.write_bytes(b'abc')
        with self.assertRaisesRegex(ValueError, 'changed'):
            self.send(callback=event)
        self.assertFalse(self.receipt['complete'])
