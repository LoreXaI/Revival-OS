#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Read only the Samba inputs and the five S1 entries of RC-INT-01 images."""
import hashlib
import os
from pathlib import Path
import re
import subprocess
import sys


def require(condition, label):
    if not condition:
        raise ValueError(f"mismatch: {label}")


def debug(image, op, name):
    require(re.fullmatch(r"[a-zA-Z0-9._/-]+", name) and ".." not in name, "manifest entry")
    value = subprocess.check_output(["debugfs", "-R", f"{op} /{name}", image],
                                    stderr=subprocess.DEVNULL, env=dict(os.environ, LC_ALL="C"))
    require(value, name)
    return value


def validate(root, image, expected):
    with image.open("rb") as stream:
        require(hashlib.file_digest(stream, "sha256").hexdigest() == expected, "image SHA-256")
    print(f"{expected}  {image.name}")
    for manifest in ("samba-cesa", "samba-s1"):
        name = f"usr/share/revival/{manifest}/SHA256SUMS"
        records = debug(image, "cat", name)
        require(records == (root / name).read_bytes(), name)
        for line in records.decode("ascii").splitlines():
            sha, name = line.split()
            require(hashlib.sha256(debug(image, "cat", name)).hexdigest() == sha, name)
    for line in (root.parent / "overlay.sha256").read_text().splitlines():
        sha, name = line.split()
        info = debug(image, "stat", name).decode()
        mode = "0644" if name.endswith("/SHA256SUMS") else "0755"
        require(re.search(rf"Type:\s+regular\s+Mode:\s+{mode}\b", info), name)
        require(re.search(r"User:\s+0\s+Group:\s+0\b", info), name)
        require(hashlib.sha256(debug(image, "cat", name)).hexdigest() == sha, name)
    info = debug(image, "stat", "usr/sbin/revival-smb-read-write")
    require(b'Fast link dest: "revival-smb-read-only"' in info, "access symlink")
    config = debug(image, "cat", "etc/revival/smb-read-only.conf")
    require(config == (Path(__file__).resolve().parents[2] /
                        "buildroot/full-system/smb-read-only.conf").read_bytes(), "base configuration")
    print(f"{hashlib.sha256(config).hexdigest()}  etc/revival/smb-read-only.conf")
    print("PASS five files, owners, modes, two package manifests, access symlink and base configuration")


if __name__ == "__main__":
    validate(Path(sys.argv[1]) / "root", Path(sys.argv[2]), sys.argv[3])
