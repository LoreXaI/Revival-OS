#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Negative controls on private in-memory p1 copies. No guest, no image writes."""
import argparse
import json
from pathlib import Path

from compose import CORE, FILES, INODES, PINS, SIZE, blocks, debug, delta, digest, p1, read, require


def exercise(image, output):
    original = read(image, p1.P1["REF"])
    path = output / "candidate.ext4"
    report = json.loads(read(output / "p1.json"))
    trial = bytearray(read(path, report["p1"]))
    modules = {name: debug(path, "cat " + FILES[name]) for name in report["changed_modules"]}
    require(all(digest(v) != PINS[k] for k, v in modules.items()), "real changes")
    require(delta(original, trial, modules) == report["changed_4KiB_blocks"], "positive")
    withhold = {"unchanged file": 9000*SIZE, "bitmap": 17*SIZE + 1,
                "free blocks": 0x40c, "inode mode": INODES[CORE]}
    for name, data in modules.items():
        inode = INODES[name]
        ids = blocks(trial, inode, len(data))
        for label, offset in (("inode size", inode+4), ("extent address", inode+60),
                              ("module bytes", ids[0]*SIZE), ("tail", (ids[-1]+1)*SIZE-1)):
            withhold[name + " " + label] = offset
    for reason, offset in withhold.items():
        trial[offset] ^= 1
        try:
            delta(original, trial, modules)
        except ValueError:
            pass
        else:
            raise ValueError("unexpected acceptance " + reason)
        finally:
            trial[offset] ^= 1
    return dict(p1=digest(trial), rejected=list(withhold), positive=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("image", type=Path)
    cli.add_argument("out", type=Path)
    args = cli.parse_args()
    print(json.dumps(exercise(args.image, args.out), indent=2, sort_keys=True))
