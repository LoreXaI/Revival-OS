from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from diagv3.rr.summary import reduce


class MatrixTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.log = Path(tmp.name) / "console"
        self.text = ""
        for size, rr, mode in [(128,0,"native"), (128,4096,"native"),
                               (128,4096,"stream"), (128,0,"stream"),
                               (512,0,"native"), (1024,0,"native"),
                               (1024,4096,"native"), (8192,0,"native"),
                               (8192,4096,"native"), (128,0,"native")]:
            self.text += f"\nMATRIX {size} {rr} {mode}\n"
            for dev in ("sdb", "sdc"):
                self.text += f"PRE {dev} 0 0 0 0 0 0 0 0 0\n"
            self.text += f"DATA32 {mode} OK\n"
            for dev in ("sdb", "sdc"):
                self.text += f"POST {dev} 17 0 32768 0 0 0 0 0 0\n"
        self.text += "PASS-MATRIX\n"

    def test_sums(self):
        self.log.write_text(self.text)
        data = reduce(self.log)
        self.assertEqual(len(data["rows"]), 10)
        self.assertFalse(data["overlap_measured"])
        self.assertEqual(data["rows"][3]["total_reads"], 34)

    def test_reject(self):
        for old, new in (("PASS-MATRIX", "halt"), ("DATA32 stream OK","bad"),
                         ("8192 4096", "8192 0"), ("32768","32767"),
                         ("POST sdb 17 0 32768 0 0 0 0 0 0","POST sdb 17 0 32768 0 0 0 0 0 1"),
                         ("PASS-MATRIX","Oops: 0\nPASS-MATRIX")):
            with self.subTest(old=old):
                self.log.write_text(self.text.replace(old, new, 1))
                with self.assertRaises(ValueError):
                    reduce(self.log)
