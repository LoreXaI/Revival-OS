#!/usr/bin/env python3
"""Compare independently generated profile receipts and all staged module bytes."""
import json
from pathlib import Path
import sys

from audit import RELEASE, describe, need, table


def load(path):
    return json.loads(path.read_text())


def check_tree(actual, profile):
    need(actual == profile["modules"], "staged modules differ from profile")


def verify(work, expected):
    for name in ("inputs", "compare", "REF", "OFF", "ON"):
        rel = name+".json"
        need((work/"reports"/rel).read_bytes() == (expected/rel).read_bytes(), rel)
        if name in ("inputs", "compare"):
            continue
        row = load(expected/rel)
        out = work/"historical/kernel" if name == "REF" else work/name
        for output, pinned in row["output"].items():
            need(describe(out/output) == pinned, name+" "+output)
        if name != "REF":
            need(table(out/"rescue") == row["boot"]["assembled"], name+" boot files")
            need(table(work/("full-"+name)/"lib/modules"/RELEASE) == row["full_tree"], name+" full tree")
        root = out/"modroot" if name == "REF" else work/("stage-"+name)
        tree = root/"lib/modules"/RELEASE
        need(not any(f.is_symlink() for f in tree.rglob("*")), "unexpected link")
        check_tree(table(tree), row)
        print(name, "verified", len(row["modules"]), "files in module tree")
    off, on = [load(expected/(x+".json")) for x in ("OFF","ON")]
    path = "kernel/crypto/async_tx/async_tx.ko"
    need(off["vermagic"] == on["vermagic"] and off["modules"][path] != on["modules"][path],
         "expected identical vermagic but different async_tx modules")
    need(off["output"]["arch/arm/boot/zImage"] != on["output"]["arch/arm/boot/zImage"],
         "expected different kernels")
    # A mixed inventory is enough to test rejection. Never write into a tree.
    for wanted, other in ((off, on), (on, off)):
        try:
            check_tree(wanted["modules"] | {path:other["modules"][path]}, wanted)
        except ValueError:
            continue
        raise ValueError("accepted mixed module manifest")
    print("Both mixed inventories rejected despite matching vermagic")


if __name__ == "__main__":
    verify(*map(Path, sys.argv[1:]))
