# SPDX-License-Identifier: GPL-2.0-or-later
from pathlib import Path
import subprocess as sp
import tempfile
import unittest

from decode import decode

HERE = Path(__file__).resolve().parent


class TestRC01(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source = (HERE / "rc01.h").read_text().splitlines()
        with tempfile.TemporaryDirectory() as d:
            header = Path(d) / "observer.inc"
            header.write_text("\n".join(line for line in source if not line.startswith("#include")) + "\n")
            exe = Path(d) / "replay"
            sp.run(["cc", "-std=gnu11", "-Wall", "-Werror", "-Wno-unused-variable",
                    "-Wno-unused-const-variable", "-I", d, HERE / "fixture.c", "-o", exe], check=True)
            cls.capture = sp.check_output([exe], timeout=10)

    def test_exact(self):
        result = decode(self.capture)
        self.assertTrue(result["complete"])
        self.assertEqual(result["totals"], dict(elapsed_ns=65*1050000, blocks=65,
            logical_bytes=64*65536 + 7*512, pages=1025, partial=1, switched=0, ge_1ms=65))
        self.assertEqual(len(result["groups"]), 2)

    def test_malformed(self):
        for size in (0, 60, 120, len(self.capture)-1):
            with self.assertRaises(ValueError):
                decode(self.capture[:size])
        for offset in (0, 4, 8, 12, 16, 20, 24, 28, 40, 52, 64, 80, 104, 108, 112, 116, 120, 124):
            malformed = bytearray(self.capture)
            malformed[offset:offset+4] = b"\xff"*4
            if offset == 16:
                malformed[offset:offset+4] = b"\x00"*4
            with self.subTest(offset=offset), self.assertRaises(ValueError):
                decode(malformed)


if __name__ == "__main__":
    unittest.main()
