# SPDX-License-Identifier: GPL-3.0-or-later
"""Materialize a separate, offline-only reader from the sealed stock sources."""
from pathlib import Path
import hashlib
import shutil
import sys

BASE = Path(__file__).resolve().parent.parent
READER = "bc522c8c003674441587eca9d347fd32ca4a2c1e417b89eb70cc3ff56cc746ec"
POLICY = "9360b1a65dfb81e885f0de1fa3e0f05323cd3fc30c5ed8377693b8cb21be9e7f"


def pinned(path, digest):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(path.name)
    return data.decode()


def prepare(source, dest):
    shell = pinned(source, POLICY)
    reader = pinned(BASE / "health/health_reader.c", READER)
    dest.mkdir(mode=0o700)
    for sub in ("protocol", "health", "irq", "fd", "listener"):
        shutil.copytree(BASE / sub, dest / sub, ignore=shutil.ignore_patterns("__pycache__"))
    for old in ("16b2f2236ae465db13aae9ce05152adfcb638ce72432d649fd1a13281d58248e",
                "bfaabcb60e95c4ea61991155e88d273bf75a08306506f2fa0cfeb6613d639150"):
        if reader.count(old) != 1:
            raise ValueError("unexpected storage pin")
        reader = reader.replace(old, POLICY)
    # The target replaces gates by rename. Holding the old inode open until
    # after the final check rules out inode reuse inside the observation.
    reader = reader.replace("static const char *observe(", "static const char *sample_body(")
    check = (BASE / "functional/guard.inc").read_text()
    reader = reader.replace("static int channel(", check + "\nstatic int channel(")
    (dest / "health/health_reader.c").write_text(reader)
    # The test fixture appends exactly one newline.
    fixture = dest / "health/fixture.py"
    fixture.write_text(fixture.read_text().replace("'storage-protection fixture'", repr(shell.removesuffix("\n"))))
    test = dest / "health/test_reader.py"
    test.write_text(test.read_text().replace("        for script,stage in", """        for marker in ('pending','overflow'):
            key='run/revival-storage-protection/'+marker
            pair('storage',change(key,b'queued'),fail('storage',2))
            with change(key,b''):
                expect(fail('storage'),1)
            path=root/key
            path.symlink_to('not-present')
            try:expect(fail('storage'),1)
            finally:path.unlink()
            expect(ok(1))
        pair('storage',change(PROTECTION,b'storage-protection fixture\\n'),fail('storage',2))
        for script,stage in"""))


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("prepare.py STORAGE_PROTECTION_SH NEW_DIRECTORY")
    prepare(Path(sys.argv[1]), Path(sys.argv[2]))
