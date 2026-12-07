#!/usr/bin/env python3
"""Append the private LAN administration overlay to a Buildroot initramfs."""

import argparse
import gzip
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("rootfs", "gen-init-cpio", "host-key", "authorized-key", "output"):
        parser.add_argument(f"--{name}", required=True, type=Path)
    parser.add_argument("--link-local", choices=("eth0", "eth1"))
    args = parser.parse_args()

    key = args.authorized_key.read_bytes().splitlines()
    if len(key) != 1 or not re.fullmatch(rb"ssh-ed25519 [A-Za-z0-9+/=]+(?: [^\r\n]*)?", key[0]):
        parser.error("expected one authorized Ed25519 public key")
    subprocess.run(["ssh-keygen", "-lf", args.authorized_key], check=True, stdout=subprocess.DEVNULL)
    host_key = args.host_key.read_bytes()
    if len(host_key) != 83 or not host_key.startswith(b"\0\0\0\x0bssh-ed25519"):
        parser.error("expected a Dropbear Ed25519 host key")

    os.umask(0o077)
    with tempfile.TemporaryDirectory(prefix="revival-provision-") as scratch:
        stage = Path(scratch)
        (stage / "admin.pub").write_bytes(key[0] + b"\n")
        (stage / "host").write_bytes(host_key)
        spec = [
            "dir /root 0700 0 0",
            "dir /root/.ssh 0700 0 0",
            "file /root/.ssh/authorized_keys admin.pub 0600 0 0",
            "dir /etc/dropbear 0700 0 0",
            "file /etc/dropbear/host_key host 0600 0 0",
        ]
        if args.link_local:
            (stage / "link-local").write_text(args.link_local + "\n")
            spec.append("file /etc/revival/link-local link-local 0600 0 0")
        (stage / "spec").write_text("\n".join(spec) + "\n")
        overlay = subprocess.check_output([args.gen_init_cpio.resolve(), "-t", "0", "spec"], cwd=stage)

    with args.rootfs.open("rb") as base:
        if base.read(2) != b"\x1f\x8b":
            parser.error("expected a gzip-compressed Buildroot cpio archive")
        base.seek(0)
        with args.output.open("xb") as provisioned:
            shutil.copyfileobj(base, provisioned)
            provisioned.write(gzip.compress(overlay, mtime=0))


if __name__ == "__main__":
    main()
