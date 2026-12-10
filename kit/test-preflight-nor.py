#!/usr/bin/env python3
"""Exercise the offline NOR preflight with synthetic regular files."""

import gzip
from hashlib import sha256
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


PREFLIGHT = Path(__file__).with_name("preflight-nor.py")
API = runpy.run_path(str(PREFLIGHT))
MTD_TABLE = """dev:    size   erasesize  name
mtd0: 00080000 00040000 "U-Boot"
mtd1: 00200000 00040000 "Kernel"
mtd2: 00900000 00040000 "RootFS"
mtd3: 00300000 00040000 "RootFS2"
mtd4: 00040000 00040000 "U-Boot Config"
mtd5: 00140000 00040000 "NAS Config"
"""


class Preflight(unittest.TestCase):
    def setUp(self):
        workspace = Path(self.enterContext(TemporaryDirectory()))
        self.mtd = workspace / "mtd.txt"
        self.first = workspace / "nor-first.bin"
        self.second = workspace / "nor-second.bin"
        self.rescue = workspace / "rescue"
        self.rescue.mkdir()
        self.mtd.write_text(MTD_TABLE)
        self.before = b"".join(bytes([index]) * 0x40000 for index in range(64))
        self.first.write_bytes(self.before)
        self.second.write_bytes(self.before)
        self.kernel = API["NOR"]["legacy"](b"K" * 0x190000, 2, 0, 0x04000000, b"synthetic kernel")
        self.rootfs = gzip.compress(b"070701" + bytes(32)).ljust(0x900000, b"\0")
        self.write_pair(self.kernel, self.rootfs)

    def write_pair(self, kernel, rootfs):
        (self.rescue / "revival-direct.uImage").write_bytes(kernel)
        (self.rescue / "RootFS1-stock.bin").write_bytes(rootfs)
        (self.rescue / "SHA256SUMS").write_text(
            f"{sha256(kernel).hexdigest()}  revival-direct.uImage\n"
            f"{sha256(rootfs).hexdigest()}  RootFS1-stock.bin\n"
        )

    def run_report(self):
        return API["report"](self.mtd, self.first, self.second, self.rescue)

    def test_exact_footprint(self):
        result = subprocess.run([
            sys.executable, PREFLIGHT, "--mtd-map", self.mtd, "--nor-first", self.first,
            "--nor-second", self.second, "--rescue", self.rescue,
        ], check=True, capture_output=True, text=True)
        report = json.loads(result.stdout)
        expected = bytearray(self.before)
        expected[0x200000:0x3c0000] = self.kernel.ljust(0x1c0000, b"\xff")
        expected[0x400000:0xd00000] = self.rootfs
        self.assertEqual(report["nor"]["expected_sha256"], sha256(expected).hexdigest())
        self.assertEqual(report["nor"]["before_sha256"], sha256(self.before).hexdigest())
        self.assertEqual([(item["offset_bytes"], item["length_bytes"]) for item in report["replacement_ranges"]],
                         [(0x200000, 0x1c0000), (0x400000, 0x900000)])
        for index in (0, 3, 4, 5, 6):
            region = report["regions"][index]
            self.assertEqual(region["expected_sha256"], region["before_sha256"])
        self.assertEqual(self.first.read_bytes(), self.before)
        self.assertEqual(self.second.read_bytes(), self.before)

    def test_rejects_bad_geometry(self):
        self.mtd.write_text(MTD_TABLE.replace('00040000 "Kernel"', '00020000 "Kernel"'))
        with self.assertRaisesRegex(ValueError, "MTD table differs"):
            self.run_report()

    def test_rejects_disagreement_and_short_dump(self):
        self.second.write_bytes(b"\xff" + self.before[1:])
        with self.assertRaisesRegex(ValueError, "NOR copies disagree"):
            self.run_report()
        self.second.write_bytes(self.before[:-1])
        with self.assertRaisesRegex(ValueError, "exactly 16 MiB"):
            self.run_report()

    def test_rejects_repeated_or_nonregular_input(self):
        self.second.unlink()
        os.link(self.first, self.second)
        with self.assertRaisesRegex(ValueError, "two distinct files"):
            self.run_report()
        self.second.unlink()
        os.mkfifo(self.second)
        with self.assertRaisesRegex(ValueError, "expected a regular file"):
            self.run_report()
        self.second.unlink()
        self.second.symlink_to(self.first)
        with self.assertRaisesRegex(ValueError, "expected a regular file"):
            self.run_report()

    def test_rejects_artifact_hash_and_crc_failures(self):
        modified = self.kernel[:-1] + b"!"
        (self.rescue / "revival-direct.uImage").write_bytes(modified)
        with self.assertRaisesRegex(ValueError, "incorrect SHA-256"):
            self.run_report()
        self.write_pair(modified, self.rootfs)
        with self.assertRaisesRegex(ValueError, "CRC"):
            self.run_report()

    def test_rejects_other_kernel_footprints_and_root_padding(self):
        small = API["NOR"]["legacy"](b"K" * 0x100000, 2, 0, 0x04000000, b"synthetic kernel")
        self.write_pair(small, self.rootfs)
        with self.assertRaisesRegex(ValueError, "seven-eraseblock footprint"):
            self.run_report()
        self.write_pair(self.kernel, self.rootfs[:-1] + b"!")
        with self.assertRaisesRegex(ValueError, "padded with zeros"):
            self.run_report()


if __name__ == "__main__":
    unittest.main()
