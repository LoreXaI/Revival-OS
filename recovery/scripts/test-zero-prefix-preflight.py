#!/usr/bin/env python3
"""Exercise the historical NOR model with the kit's synthetic files."""

from hashlib import sha256
import json
from pathlib import Path
import runpy
import subprocess
import sys
import unittest


SCRIPT = Path(__file__).with_name("zero-prefix-preflight.py")
MODEL = runpy.run_path(str(SCRIPT))
KIT = runpy.run_path(str(MODEL["REPO"] / "kit/test-preflight-nor.py"))


class HistoricalPreflight(KIT["Preflight"]):
    # Reuse the kit's invalid geometry, capture and artifact tests with the historical model.
    def run_report(self):
        return MODEL["plan"](self.mtd, self.first, self.second, self.rescue)

    def test_exact_footprint(self):
        self.kernel = KIT["API"]["NOR"]["legacy"](b"K" * 0x190000 + b"\xff", 2, 0, 0x04000000, b"test")
        self.write_pair(self.kernel, self.rootfs)
        result = subprocess.run([
            sys.executable, SCRIPT, "--mtd-map", self.mtd, "--nor-first", self.first,
            "--nor-second", self.second, "--bundle", self.rescue,
        ], check=True, capture_output=True, text=True)
        report = json.loads(result.stdout)
        expected = bytearray(self.before)
        expected[0x200000:0x3c0000] = self.kernel.ljust(0x1c0000, b"\0")
        expected[0x400000:0xd00000] = self.rootfs
        self.assertEqual(report["padding"], "0x00")
        self.assertEqual(report["full"]["expected_sha256"], sha256(expected).hexdigest())
        self.assertEqual(report["prefix"]["expected_sha256"], sha256(expected[0x200000:0x3c0000]).hexdigest())
        generic = super().run_report()
        self.assertNotEqual(report["full"]["expected_sha256"], generic["nor"]["expected_sha256"])
        for index, region in enumerate(report["regions"]):
            self.assertEqual(region["changed"], index in (1, 2))
            if index != 1:
                self.assertEqual(region["expected_sha256"], generic["regions"][index]["expected_sha256"])
        self.assertEqual(self.first.read_bytes(), self.before)
        self.assertEqual(self.second.read_bytes(), self.before)


if __name__ == "__main__":
    unittest.main()
