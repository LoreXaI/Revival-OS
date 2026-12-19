#!/usr/bin/env python3
"""Model the historical TS-419P+ NOR writer's zero padding on copied files only."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import runpy
import zlib


REPO = Path(__file__).resolve().parents[2]
PRE = runpy.run_path(str(REPO / "kit/preflight-nor.py"))


def plan(table, first, second, bundle):
    PRE["verify_map"](table)
    before = PRE["read_baseline"](first, second)
    layout = PRE["LAYOUT"]
    _, kernel_start, kernel_size = layout[1]
    _, rootfs_start, rootfs_size = layout[2]
    prefix_size = PRE["KERNEL_PREFIX"]
    verified, rootfs = PRE["rescue_pair"](bundle, rootfs_size)

    # Keep every validated uImage byte, including any trailing 0xff in the payload.
    # Derive its length from the same header the kit checked, without reopening it.
    header = PRE["NOR"]["IMAGE_HEADER"]
    image_size = header.size + header.unpack_from(verified)[3]
    zero_prefix = verified[:image_size].ljust(prefix_size, b"\0")
    prefix_end = kernel_start + prefix_size
    expected = (before[:kernel_start] + zero_prefix + before[prefix_end:rootfs_start]
                + rootfs + before[rootfs_start + rootfs_size:])

    def info(name, start, length):
        old = before[start:start + length]
        new = expected[start:start + length]
        return {
            "region": name, "bytes": length, "changed": old != new,
            "before_sha256": sha256(old).hexdigest(),
            "expected_sha256": sha256(new).hexdigest(),
        }

    return {
        "padding": "0x00", "prefix_bytes": prefix_size,
        "full": info("NOR", 0, len(before)),
        "regions": [info(f"mtd{i} {name}", start, length)
                    for i, (name, start, length) in enumerate(layout)]
                   + [info("mtd1 last block", prefix_end, kernel_size - prefix_size)],
        "prefix": info("mtd1 prefix", kernel_start, prefix_size),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("mtd-map", "nor-first", "nor-second", "bundle"):
        parser.add_argument("--" + name, required=True, type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(plan(args.mtd_map, args.nor_first, args.nor_second, args.bundle), indent=2))
    except (OSError, ValueError, zlib.error) as error:
        parser.exit(1, f"Historical NOR preflight failed: {error}\n")


if __name__ == "__main__":
    main()
