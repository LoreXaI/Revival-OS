#!/usr/bin/env python3
"""Wrap an existing signed two-partition Revival release for SWUpdate check mode."""

import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import tempfile


ROOT_BYTES = 128 * 1024**2
MAX_BUNDLE = 96 * 1024**2
CHUNK = 1024**2


def chunks(path):
    with path.open("rb") as stream:
        while data := stream.read(CHUNK):
            yield data


def fixed_file(path, limit):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= limit:
        raise ValueError(f"Invalid source file or length: {path.name}")
    return info.st_size


def compressed_root(source, destination, expected):
    if fixed_file(source, ROOT_BYTES) != ROOT_BYTES:
        raise ValueError(f"Unexpected root image length: {source.name}")
    digest = hashlib.sha256()
    with destination.open("xb") as output, gzip.GzipFile(filename="", fileobj=output, mode="wb",
                                                          compresslevel=1, mtime=0) as compressed:
        for data in chunks(source):
            digest.update(data)
            compressed.write(data)
    if digest.hexdigest() != expected:
        raise ValueError(f"Root image digest differs from the signed manifest: {source.name}")


def wire_descriptor(paths):
    rows = []
    for path in paths:
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        rows.append(f'  {{ filename = "{path.name}"; type = "dummy"; sha256 = "{digest}"; }}')
    return ('software = {\n version = "1.0";\n files: (\n' + ",\n".join(rows) + "\n );\n};\n").encode()


def cpio_header(inode, name, size, crc):
    mode = stat.S_IFREG | 0o400 if size else 0
    name = name.encode() + b"\0"
    fields = (inode, mode, 0, 0, 1, 0, size, 0, 0, 0, 0, len(name), crc)
    header = ("070702" + "".join(f"{field:08x}" for field in fields)).encode() + name
    return header + b"\0" * (-len(header) % 4)


def archive_members(output, paths):
    for inode, path in enumerate(paths, 1):
        size = fixed_file(path, MAX_BUNDLE)
        crc = sum(map(sum, chunks(path))) & 0xFFFFFFFF
        output.write(cpio_header(inode, path.name, size, crc))
        for data in chunks(path):
            output.write(data)
        output.write(b"\0" * (-size % 4))
    output.write(cpio_header(len(paths) + 1, "TRAILER!!!", 0, 0))
    output.write(b"\0" * (-output.tell() % 512))


def build(bundle, release_key, signer, target):
    manifest = bundle / "release.json"
    signature = bundle / "release.sig"
    fixed_file(manifest, 16384)
    if fixed_file(signature, 64) != 64:
        raise ValueError("Invalid detached Ed25519 signature length")
    subprocess.run(["openssl", "pkeyutl", "-verify", "-rawin", "-pubin", "-inkey", release_key,
                    "-in", manifest, "-sigfile", signature], check=True, capture_output=True)
    data = json.loads(manifest.read_bytes())
    if data["format"] != 1 or data["platform"] != "qnap-ts419p-plus-armv5" or len(data["images"]) != 2:
        raise ValueError("Expected the signed two-partition system release format")
    with tempfile.TemporaryDirectory(prefix="revival-system-swu-") as temporary:
        stage = Path(temporary)
        files = [manifest, signature]
        for role in ("candidate", "rollback"):
            output = stage / f"{role}.ext4.gz"
            compressed_root(bundle / f"{role}.ext4", output, data["images"][role])
            files.append(output)
        description = stage / "sw-description"
        description.write_bytes(wire_descriptor(files))
        desc_sig = stage / "sw-description.sig"
        subprocess.run(["openssl", "rsa", "-in", signer, "-check", "-noout"], check=True, capture_output=True)
        subprocess.run(["openssl", "dgst", "-sha256", "-sign", signer, "-out", desc_sig, description], check=True)
        paths = [description, desc_sig, *files]
        # Header/trailer/padding are bounded independently before creating output.
        if sum(path.stat().st_size for path in paths) + 2048 > MAX_BUNDLE:
            raise ValueError("System SWU exceeds 96 MiB")
        with os.fdopen(os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as output:
            archive_members(output, paths)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path, help="directory with signed release and both raw images")
    parser.add_argument("trusted_release_key", type=Path, help="trusted Ed25519 public key")
    parser.add_argument("rsa_signer", type=Path, help="RSA private key for the outer descriptor")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    build(args.bundle, args.trusted_release_key, args.rsa_signer, args.output)


if __name__ == "__main__":
    main()
