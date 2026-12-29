#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Reuse the unchanged OPT-01 writer rehearsal on one explicitly pinned USB route."""
import argparse
import json
import os
from pathlib import Path
from types import FunctionType

from compose import OLD, digest, p1, read, require
import rescue96

RUNNER = "1c18b69fa995df4ec99071ea898759e169fd7d56c1ace06858945ff18a4388cc"


def route(image, pin):
    data = read(image, pin)
    if pin in p1.P1.values():
        return
    require(image.name == "candidate.ext4", "composition name")
    report = json.loads(read(image.with_name("p1.json")))
    require(report["campaign"] == "RAID1-OPT-02" and report["p1"] == digest(data) and
            report["rollback"] == p1.P1["REF"] and report["signed_for_device"] is False,
            "composition receipt")


def rehearse(args):
    read(OLD / "rescue96.py", RUNNER)
    require(args.source_pin != args.target_pin, "identical endpoint")
    route(args.reference, args.source_pin)
    route(args.target, args.target_pin)
    read(args.archive, p1.RAM)
    require(args.target.suffix == ".ext4", "target path")
    args.images = args.target.parent
    args.variant = args.target.stem
    require(args.images / (args.variant + ".ext4") == args.target, "target name")
    scope = dict(rescue96.run.__globals__, P1={"REF": args.source_pin},
                 TARGETS={args.variant: args.target_pin})
    if not args.run:
        return {"source": args.source_pin, "target": args.target_pin, "runner": RUNNER,
                "guest_started": False}
    report = FunctionType(rescue96.run.__code__, scope)(args)
    require(report["initial_final_p1"] == args.source_pin and report["variant_p1"] == args.target_pin,
            "route mismatch")
    report.update(runner=RUNNER, guest_started=True)
    return report


if __name__ == "__main__":
    os.umask(0o077)
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("lab", "archive", "reference", "target", "output"):
        cli.add_argument(name, type=lambda s: Path(s).absolute())
    cli.add_argument("source_pin")
    cli.add_argument("target_pin")
    cli.add_argument("--run", action="store_true", help="actually run the ARM926 guest with ephemeral keys")
    args = cli.parse_args()
    text = json.dumps(rehearse(args), indent=2, sort_keys=True) + "\n"
    if args.run:
        (args.output / "rescue96.json").write_text(text)
    print(text, end="")
