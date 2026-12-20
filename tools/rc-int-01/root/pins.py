"""Attest the cross compiler, static kit and headers before linking."""
import hashlib
import json
import os
from pathlib import Path
from sys import argv


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check():
    kit = Path(os.environ["KIT"]) / "inputs"
    util = Path(os.environ["UTIL"])
    hashes = {"libjansson": digest(kit/"lib/libjansson.a"), "cc": digest(Path(os.environ["CC"]))}
    for lib in ("libfdisk", "libblkid", "libuuid"):
        hashes[lib] = digest(util/".libs"/(lib+".a"))
    for name in ("include", "arm-linux-gnueabi"):
        tree = kit/name
        files = {str(p.relative_to(tree)): digest(p) for p in tree.rglob("*") if p.is_file()}
        hashes[name] = hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()
    if hashes != json.loads(Path(__file__).with_name("build-inputs.json").read_text()):
        raise ValueError("toolchain or SDK drift")
    crypto = Path(argv[1]) / "usr/lib/libcrypto.so.3"
    if digest(crypto) != "8e2f9112134c98bcca5d78d51e522307f4848178f5248dc6d4cc0c94f4241446":
        raise ValueError("r4 libcrypto drift")


if __name__ == "__main__":
    check()
