from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from image_ext4 import read_checked


@unittest.skipUnless(shutil.which("debugfs") and shutil.which("mkfs.ext4"), "requires e2fsprogs")
class ImageFileTest(unittest.TestCase):
    def setUp(self):
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        root = Path(workspace.name)
        self.image = root / "test.ext4"
        with self.image.open("wb") as stream:
            stream.truncate(8 * 1024**2)
        source = root / "tree"
        (source / "config").mkdir(parents=True)
        self.content = b"standby_policy=enabled\n"
        (source / "config" / "policy").write_bytes(self.content)
        (source / "config" / "empty").touch()
        subprocess.run(["mkfs.ext4", "-q", "-d", source, self.image],
                       check=True, capture_output=True, timeout=15)

    def test_exact_pinned_file(self):
        self.assertEqual(read_checked(self.image, "/config/policy", sha256(self.content).hexdigest()), self.content)

    def test_wrong_digest(self):
        with self.assertRaisesRegex(ValueError, "digest does not match"):
            read_checked(self.image, "/config/policy", "f" * 64)

    def test_missing_internal_path(self):
        with self.assertRaisesRegex(ValueError, "diagnostics"):
            read_checked(self.image, "/config/missing", sha256(b"").hexdigest())

    def test_existing_empty_file(self):
        with self.assertRaisesRegex(ValueError, "empty"):
            read_checked(self.image, "/config/empty", sha256(b"").hexdigest())

    def test_directory_used_as_image(self):
        with self.assertRaisesRegex(ValueError, "image file"):
            read_checked(self.image.parent, "/config/policy", sha256(b"").hexdigest())

    def test_debugfs_warning_with_correct_bytes(self):
        completed = subprocess.CompletedProcess(args=[], returncode=0, stdout=self.content,
                                                stderr=b"debugfs 1.47.2 (1-Jan-2025)\nwarning\n")
        with patch("image_ext4.subprocess.run", return_value=completed):
            with self.assertRaisesRegex(ValueError, "diagnostics"):
                read_checked(self.image, "/config/policy", sha256(self.content).hexdigest())


if __name__ == "__main__":
    unittest.main()
