#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""DIAG-REF only. A larger instrumented module needs one more ext4 block."""
import argparse
import json
import os
from pathlib import Path
import runpy
import struct

from p1 import KO, MD, OVERLAY, P1, catalog, digest, read, require

DIAG = "3e6d3c09aedc7dc62b41f19b967aad30849d4ef03b51ff196f9d075bf2fdc661"
TARGET = "9c8dbab1eaeff4c8e791c9ad0deb7a5176e02acf52b2c4aa485dedfdee6c9d9b"


def delta(original, trial, module):
    """Derive the expected extra allocation independently of debugfs."""
    require(len(original) == len(trial) == 128 << 20, "p1 size")
    expected = bytearray(original)
    block, inode, head, last = 4096, 131 * 4096, 26292 * 4096, 29672
    # Group 0. Require exactly one additional bit in the allocation bitmap.
    byte, bit = divmod(last, 8)
    require(not expected[17*block+byte] & (1 << bit), "block already allocated")
    expected[17*block+byte] |= 1 << bit
    for fmt, offset in (("<I", 0x40c), ("<H", block+12)):
        free, = struct.unpack_from(fmt, expected, offset)
        struct.pack_into(fmt, expected, offset, free-1)
    # File size, i_blocks (512 B units), second leaf extent in the inode.
    struct.pack_into("<I", expected, inode+4, len(module))
    struct.pack_into("<I", expected, inode+28, 88)
    struct.pack_into("<H", expected, inode+42, 2)
    struct.pack_into("<IHHI", expected, inode+64, 10, 1, 0, last)
    expected[head:head+10*block] = module[:10*block]
    expected[last*block:(last+1)*block] = module[10*block:].ljust(block, b"\0")
    # e2fsck verifies the derived checksums. Only the writer accounting
    # and the superblock, bitmap, group and inode checksums remain variable.
    for offset, length in ((0x578, 8), (0x7fc, 4), (block+24, 2), (block+30, 2),
                           (block+56, 2), (inode+124, 2), (inode+130, 2)):
        expected[offset:offset+length] = trial[offset:offset+length]
    require(trial == expected, "unexpected DIAG-REF delta")
    return [0, 1, 17, 131, *range(26292, 26302), last]


def build(args):
    tool = args.phy01 / "kernel/phy01/package.py"
    read(tool, OVERLAY)
    overlay = runpy.run_path(str(tool))["overlay"]
    original = read(args.image, P1["REF"])
    module = read(args.module, DIAG)
    args.output.mkdir(mode=0o700)
    path = args.output / "DIAG-REF.ext4"
    with path.open("xb") as dest:
        dest.write(original)
    overlay(path, {MD: module}, {MD: KO["REF"]})
    trial = read(path)
    changed = delta(original, trial, module)
    require(digest(trial) == TARGET, "DIAG p1 identity")
    deps = catalog(path, module)
    note = module[52:88]
    require(note[:16].hex() == "040000001400000003000000474e5500", "ELF note")
    read(args.image, P1["REF"])
    return dict(variant="DIAG-REF", module=DIAG, note_sha256=digest(note),
                build_id=note[16:].hex(), bytes=len(module), p1=TARGET,
                rollback=P1["REF"], modules_dep=deps, changed_4KiB_blocks=changed,
                installed=False, signed_for_device=False, rescue_tested=False)


if __name__ == "__main__":
    os.umask(0o077)
    os.environ.update(LC_ALL="C", TZ="UTC")
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("phy01", "image", "module", "output"):
        parser.add_argument(name, type=lambda s: Path(s).absolute())
    args = parser.parse_args()
    report = json.dumps(build(args), indent=2, sort_keys=True) + "\n"
    (args.output / "diag-p1.json").write_text(report)
    print(report, end="")
