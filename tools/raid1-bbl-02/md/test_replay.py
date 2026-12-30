"""Negative controls use only private copies of receipts or in-memory values."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import os
import shutil
import struct
import unittest
from replay import (SHORT, csum, data_fault, difference, member, metadata_failure,
                    read, report, sha)


@unittest.skipUnless('BBL02_LOG' in os.environ,'private guest archive required')
class TestReceipts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root=Path(os.environ['BBL02_LOG'])
        cls.before=member(cls.root/'seed1/member0',0,SHORT,131040,False)
        cls.after=member(cls.root/'m1/member0',0,SHORT,131040,True)

    def test_exact(self):
        self.assertEqual(report(self.root), read(self.root/'report-v1.json'))

    def test_data_changed(self):
        page,_,fs = self.after
        with self.assertRaisesRegex(ValueError,'data or filesystem UUID'):
            difference(self.before,(page,'changed',fs))

    def test_uuid_changed(self):
        page,h,_=self.after
        with self.assertRaisesRegex(ValueError,'data or filesystem UUID'):
            difference(self.before,(page,h,b'\0'*16))

    def test_events_changed_even_with_valid_checksum(self):
        sb,h,fs=self.after
        page=bytearray(sb)
        page[200]^=1
        struct.pack_into('<I',page,216,csum(page))
        with self.assertRaisesRegex(ValueError,'unexpected superblock delta'):
            difference(self.before,(page,h,fs))

    def test_missing_error(self):
        root=self.root/'sb0'
        text=(root/'console').read_text()
        trace=(root/'trace').read_text()
        metadata_failure(text,trace)
        with self.assertRaisesRegex(ValueError,'failed metadata'):
            metadata_failure(text.replace('Could not re-write','omitted'),trace)
        with self.assertRaisesRegex(ValueError,'failed metadata'):
            metadata_failure(text,trace.replace('133104','133105'))

    def test_forged_healthy(self):
        src=self.root/'d-exact-migrate'
        with TemporaryDirectory(dir=self.root) as scratch:
            dest=Path(scratch)
            for name in ('console','start.json','end.json','guest.sh','trace','write.conf'):
                shutil.copyfile(src/name,dest/name)
            log=dest/'console'
            log.write_text(log.read_text().replace('"status":"risk"','"status":"clear"'))
            with self.assertRaisesRegex(ValueError,'receipt'):
                data_fault(dest,False,True)
            end=read(dest/'end.json')
            end['console']=sha(log)
            (dest/'end.json').write_text(json.dumps(end))
            with self.assertRaisesRegex(ValueError,'health'):
                data_fault(dest,False,True)


if __name__=='__main__':
    unittest.main()
