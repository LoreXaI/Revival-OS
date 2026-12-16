"""Replicate an already verified encrypted TUF key without unlocking it."""

import argparse
import hashlib
import os
import re
import stat
from pathlib import Path

from cryptography.hazmat.primitives.serialization import load_pem_private_key

from tuf_catalog import ROLES, write


def archive(source: Path, digest: str, local: Path, network: Path):
    """No passwords or private decryption on the network-connected computer."""
    if not re.fullmatch(r"[a-f0-9]{64}", digest):
        raise ValueError("Expected independent SHA-256")
    if (
        source.stem not in ROLES
        or source.suffix != ".pem"
        or source.is_symlink()
        or not source.is_file()
    ):
        raise ValueError("Expected named role on transfer media")
    for folder in (local, network):
        if (
            not folder.is_dir()
            or folder.resolve() != folder.absolute()
            or folder.stat().st_mode & 0o077
        ):
            raise ValueError("Use private directories without symlinks")
    if local.stat().st_dev == network.stat().st_dev:
        raise ValueError("The second destination must be on another filesystem")
    with source.open("rb") as stream:
        raw = stream.read(4097)
    if (
        len(raw) > 4096
        or hashlib.sha256(raw).hexdigest() != digest
        or not re.fullmatch(
            rb"-----BEGIN ENCRYPTED PRIVATE KEY-----\n[A-Za-z0-9+/=\n]+-----END ENCRYPTED PRIVATE KEY-----\n",
            raw,
        )
    ):
        raise ValueError("Invalid encrypted transfer file or wrong digest")
    try:
        load_pem_private_key(raw, password=None)
    except TypeError:
        # cryptography only requests a password for encrypted input.
        pass
    else:
        raise ValueError("Unencrypted keys are forbidden")
    name = f"{source.stem}-{digest}.pem"
    for folder in (local, network):
        out = folder / name
        if not os.path.lexists(out):
            write(out, raw)
        # Resume is allowed only if both bytes and permissions match exactly.
        info = out.lstat()
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_mode & 0o077
            or info.st_nlink != 1
            or info.st_size != len(raw)
            or out.read_bytes() != raw
        ):
            raise ValueError("Backup failed verification. Check both destinations.")
    return name


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "local", "network"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    digest = input("SHA-256 annotato sulla postazione offline: ").strip().lower()
    print(
        "Due copie verificate:", archive(args.source, digest, args.local, args.network)
    )
