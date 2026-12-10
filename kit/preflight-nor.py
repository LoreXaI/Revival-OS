#!/usr/bin/env python3
"""Report the expected NOR footprint using offline TS-419P+ file copies."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import runpy
import zlib


ROOT = Path(__file__).resolve().parents[1]
NOR = runpy.run_path(str(ROOT / "recovery/nor-lab/simulate.py"))
regular = runpy.run_path(str(ROOT / "buildroot/full-system/usb-release-update.py"))["regular"]
LAYOUT = NOR["STOCK"]
ERASEBLOCK = NOR["SECTOR"]
NOR_BYTES = NOR["SIZE"]
KERNEL_PREFIX = 7 * ERASEBLOCK
KERNEL_NAME = "revival-direct.uImage"
ROOTFS_NAME = "RootFS1-stock.bin"


def read_bounded(stream, limit):
    size = os.fstat(stream.fileno()).st_size
    if not 0 < size <= limit:
        raise ValueError(f"expected a copied file between 1 and {limit} bytes")
    data = stream.read(size + 1)
    if len(data) != size:
        raise ValueError("input length changed during verification")
    return data


def read_file(path, limit):
    with regular(path) as stream:
        return read_bounded(stream, limit)


def verify_map(path):
    lines = read_file(path, 4096).decode("ascii").splitlines()
    if not lines or lines[0].split() != ["dev:", "size", "erasesize", "name"]:
        raise ValueError("expected a copied QTS /proc/mtd table")
    expected_names = {"RootFS1": "RootFS"}
    map_rows = {
        f"mtd{index}: {length:08x} {ERASEBLOCK:08x} \"{expected_names.get(name, name)}\""
        for index, (name, _, length) in enumerate(LAYOUT)
    }
    if len(lines[1:]) != len(map_rows) or {" ".join(line.split()) for line in lines[1:]} != map_rows:
        raise ValueError("MTD table differs from the qualified QTS 4.0.1 layout")


def read_baseline(first, second):
    with regular(first) as first_copy, regular(second) as second_copy:
        if os.path.samestat(os.fstat(first_copy.fileno()), os.fstat(second_copy.fileno())):
            raise ValueError("use two distinct files acquired independently")
        before = read_bounded(first_copy, NOR_BYTES)
        comparison = read_bounded(second_copy, NOR_BYTES)
    if len(before) != NOR_BYTES or len(comparison) != NOR_BYTES:
        raise ValueError("both NOR copies must be exactly 16 MiB")
    if before != comparison:
        raise ValueError("NOR copies disagree")
    return before


def rescue_pair(directory, rootfs_size):
    sums = read_file(directory / "SHA256SUMS", 4096).decode("ascii")
    kernel = read_file(directory / KERNEL_NAME, KERNEL_PREFIX)
    rootfs = read_file(directory / ROOTFS_NAME, rootfs_size)
    for name, image in ((KERNEL_NAME, kernel), (ROOTFS_NAME, rootfs)):
        matches = re.findall(rf"^([a-f0-9]{{64}})  {re.escape(name)}$", sums, re.M)
        if matches != [sha256(image).hexdigest()]:
            raise ValueError(f"missing, duplicate or incorrect SHA-256 for {name}")

    payload, load, entry = NOR["payload"](kernel, 2, 0)
    if (load, entry) != (NOR["Z_ENTRY"],) * 2 or len(payload) + 64 != len(kernel):
        raise ValueError("unexpected direct kernel uImage staging")
    if len(kernel) <= KERNEL_PREFIX - ERASEBLOCK:
        raise ValueError("kernel does not use the qualified seven-eraseblock footprint")

    stream = zlib.decompressobj(31)
    archive = stream.decompress(rootfs, (32 << 20) + 1)
    if (len(rootfs) != rootfs_size or not stream.eof or not archive.startswith(b"070701")
            or len(archive) > 32 << 20 or any(stream.unused_data)):
        raise ValueError("RootFS1 must be one raw gzip CPIO archive padded with zeros")
    return kernel.ljust(KERNEL_PREFIX, b"\xff"), rootfs


def report(mtd_map, first, second, rescue):
    verify_map(mtd_map)
    before = read_baseline(first, second)
    _, kernel_start, kernel_size = LAYOUT[1]
    _, rootfs_start, rootfs_size = LAYOUT[2]
    kernel, rootfs = rescue_pair(rescue, rootfs_size)
    kernel_end = kernel_start + KERNEL_PREFIX
    rootfs_end = rootfs_start + rootfs_size
    expected = before[:kernel_start] + kernel + before[kernel_end:rootfs_start] + rootfs + before[rootfs_end:]

    def region(name, start, length):
        end = start + length
        return {
            "region": name, "offset_bytes": start, "length_bytes": length,
            "before_sha256": sha256(before[start:end]).hexdigest(),
            "expected_sha256": sha256(expected[start:end]).hexdigest(),
        }

    regions = [region(f"mtd{index} {name}", start, length)
               for index, (name, start, length) in enumerate(LAYOUT)]
    regions.append(region("mtd1 last eraseblock", kernel_end, kernel_size - KERNEL_PREFIX))
    return {
        "nor": region("complete NOR", 0, NOR_BYTES),
        "eraseblock_bytes": ERASEBLOCK,
        "replacement_ranges": [region("mtd1 prefix", kernel_start, KERNEL_PREFIX), regions[2]],
        "regions": regions,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mtd-map", type=Path, required=True, help="regular file copied from QTS /proc/mtd")
    parser.add_argument("--nor-first", type=Path, required=True, help="first independent 16 MiB NOR copy")
    parser.add_argument("--nor-second", type=Path, required=True, help="second independent 16 MiB NOR copy")
    parser.add_argument("--rescue", type=Path, required=True, help="audited kit/pack-rescue.py output directory")
    args = parser.parse_args()
    try:
        print(json.dumps(report(args.mtd_map, args.nor_first, args.nor_second, args.rescue), indent=2))
    except (OSError, ValueError, zlib.error) as error:
        parser.exit(1, f"NOR preflight failed: {error}\n")


if __name__ == "__main__":
    main()
