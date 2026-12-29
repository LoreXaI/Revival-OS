#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Recheck one finished image against the builder, REF and the explicit p1 delta."""
import argparse
import json
import os
from pathlib import Path
import subprocess as sp

from compose import (CORE, RAID, FILES, PINS, boot, catalog, debug, delta,
                     digest, metadata, p1, read, require)


def verify(args):
    build = read(args.build / "modules.json")
    expected = json.loads(build)["variants"][args.variant]
    report = json.loads(read(args.out / "p1.json"))
    path = args.out / "candidate.ext4"
    raw = read(path, report["p1"])
    ref = read(args.image, p1.P1["REF"])
    require(report["campaign"] == "RAID1-OPT-02" and report["rollback"] == p1.P1["REF"] and
            report["boot"] == boot(args.archive, args.image) and report["phy01_overlay"] == p1.OVERLAY and
            report["installed"] is report["signed_for_device"] is False, "composition receipt")
    modules, changes = {}, {}
    for name in (CORE, RAID):
        original = debug(args.image, "cat " + FILES[name])
        require(digest(original) == PINS[name] and report["source"][name] == metadata(original),
                "reference " + name)
        rec = expected[name]
        data = read(args.build / args.variant / (name+".ko"), rec["sha256"])
        target = metadata(data)
        require(target == report["target"][name] and target["note_sha256"] == rec["note_sha256"] and
                len(data) == rec["size"], "build mismatch " + name)
        modules[name] = data
        if data != original:
            require(target["note_sha256"] != metadata(original)["note_sha256"], "ambiguous identity")
            changes[name] = data
    require(changes and report["changed_modules"] == sorted(changes), "module set")
    require(report["changed_4KiB_blocks"] == delta(ref, raw, changes), "block set")
    require(report["modules_dep"] == catalog(path, modules, changes), "dependency closure")
    sp.run(["e2fsck", "-fn", path], check=True, stdout=sp.DEVNULL)
    if args.variant in p1.P1:
        require(digest(raw) == p1.P1[args.variant], "OPT-01 reproduction")
    return dict(variant=args.variant, modules_json=digest(build), p1_json=digest(read(args.out / "p1.json")),
                p1=digest(raw), changed_modules=sorted(changes),
                live_notes={name: report["target"][name]["note_sha256"] for name in modules})


if __name__ == "__main__":
    os.umask(0o077)
    os.environ.update(LC_ALL="C", TZ="UTC")
    cli = argparse.ArgumentParser(description=__doc__)
    for key in ("image", "archive", "build", "out"):
        cli.add_argument(key, type=lambda s: Path(s).absolute())
    cli.add_argument("variant", choices=("C4", "LDMIA", "LDMIA-R", "LDMIA-U", "LDMIA-R-U", "C4-R"))
    print(json.dumps(verify(cli.parse_args()), indent=2, sort_keys=True))
