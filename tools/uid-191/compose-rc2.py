"""Reproduce the UID-only RC2 p1 update on ordinary files, without mounting."""
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "smart-final-01"))
from layer import compose_image, debug, require, sha

RC2 = "67d1d758be6438b27b4cd1c7557769adea70c3e721fdeed8bbe7e27ac8203bfa"
FILES = (
    "usr/sbin/revival-accounts",
    "usr/sbin/revival-access",
    "usr/sbin/revival-sftp-data",
    "usr/libexec/revival-observer/admin-broker",
)


def compose(src, overlay, output):
    require(src.is_file() and sha(src) == RC2, "original 1.91-rc2")
    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp) / "uid-191"
        for name in FILES:
            source = overlay / name
            require(source.is_file() and not source.is_symlink(), name)
            dest = stage / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, dest)
            dest.chmod(0o755)
            require(sha(dest) == sha(source), name)
        compose_image(src, stage, output, RC2,
                      dict(version="1.91-rc2", return_version="1.91-rc2"))
    record = json.loads((output / "p1.json").read_text())
    require(set(record["delta"]) == {"/" + name for name in FILES}, "four ELF delta")
    require(debug(output / "candidate.ext4", "cat /etc/revival/release") == b"1.91-rc2\n",
            "release")


if __name__ == "__main__":
    os.umask(0o077)
    compose(*(Path(p).resolve() for p in sys.argv[1:]))
