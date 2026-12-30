# SPDX-License-Identifier: GPL-3.0-or-later
"""Negative controls use disposable ordinary files under a private TMPDIR."""
from pathlib import Path
import os
import shutil
import sys
import tempfile
import unittest

import audit
import package_ra


class Controls(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tool = package_ra.tools(CANDIDATE)

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.dest = self.root/"pack"

    def test_bad_input_identity(self):
        # Both packaging functions must refuse the other branch's manifest.
        with self.assertRaisesRegex(ValueError, "unexpected diag.json"):
            package_ra.package(self.tool, TX, DTB, self.dest)
        with self.assertRaisesRegex(ValueError, "unexpected diag.json"):
            self.tool["package"](SOURCE, self.dest)
        self.assertFalse(self.dest.exists())

    def test_existing(self):
        self.dest.mkdir()
        with self.assertRaises(FileExistsError):
            package_ra.package(self.tool, SOURCE, DTB, self.dest)
        self.assertEqual(list(self.dest.iterdir()), [])

    def test_nested(self):
        with self.assertRaisesRegex(ValueError, "immutable source"):
            package_ra.package(self.tool, self.root, DTB, self.dest)

    def test_other_dtb(self):
        wrong = self.root/"wrong.dtb"
        wrong.write_bytes(DTB.read_bytes()[:-1])
        with self.assertRaisesRegex(ValueError, "unexpected wrong.dtb"):
            package_ra.package(self.tool, SOURCE, wrong, self.dest)

    def test_corrupt_pair(self):
        copy = self.root/"source"
        shutil.copytree(SOURCE, copy)
        for key in sorted(audit.FILES):
            with self.subTest(key=key):
                path = copy/key
                raw = path.read_bytes()
                path.write_bytes(raw[:-1])
                with self.assertRaises(ValueError):
                    package_ra.package(self.tool, copy, DTB, self.dest)
                self.assertFalse(self.dest.exists())
                path.write_bytes(raw)

    def test_non_independent(self):
        with self.assertRaisesRegex(ValueError, "independent output"):
            audit.review(SOURCE, TX, NAMED, NAMED)

    def test_untracked_file(self):
        copy = self.root/"named"
        shutil.copytree(NAMED, copy)
        (copy/"unexpected").write_text("extra")
        with self.assertRaisesRegex(ValueError, "files"):
            audit.review(SOURCE, TX, NAMED, copy)

    def test_expected(self):
        seal = package_ra.package(self.tool, SOURCE, DTB, self.dest)
        self.assertEqual(seal, audit.SEAL)
        report = audit.review(SOURCE, TX, NAMED, self.dest)
        self.assertEqual(report["receipt"], seal)
        self.assertFalse(report["installed"] or report["signed_for_device"])
        self.assertEqual(report["compared_modules"], 50)
        self.assertNotEqual(report["forward_prefix_ff"], report["model_prefix_00"])


if __name__ == "__main__":
    os.umask(0o077)
    CANDIDATE,SOURCE,DTB,TX,NAMED = map(Path,sys.argv[1:])
    unittest.main(argv=[sys.argv[0]])
