#!/usr/bin/env python3
"""Replay 69f765e Linux slices with a simulated DMA provider. No block device access."""
import argparse
import csv
import json
import os
from pathlib import Path
import subprocess as sp
import sys
import tempfile

PIN = "69f765eca8aa67ee07dc12d0590006484b780ba4"
BASE = "tools/async-tx-dma/channel"
CASES = ("partial-after-submit", "persistent-XOR-refusal")


def compare(args, work):
    git = ["git", "-C", sp.check_output(["git", "-C", args.repo, "rev-parse", "--show-toplevel"],
                                        text=True).strip()]
    data = sp.check_output(git + ["archive", PIN, BASE])
    sp.run(["tar", "-xf", "-", "-C", work], check=True, input=data)
    origin = work / BASE
    sys.path.insert(0, str(origin))
    from run import arm, checksum, need, replay
    evidence = origin / "evidence"
    reference = json.loads((evidence / "report.json").read_text())
    for name, sha in reference["scripts"].items():
        need(checksum(origin / name) == sha, name)
    summary = dict(source=PIN, scope="synthetic host provider, no hardware or MD array",
                   fit_allowed=False, reports={}, scripts=reference["scripts"],
                   fixture_sha256=checksum(evidence / "report.json"))
    for side, obj in (("OFF", args.off), ("ON", args.on)):
        old = reference["profiles"][side]
        actual = dict(config_sha256=checksum(obj / ".config"),
                      generated_sha256=checksum(obj / "include/generated/autoconf.h"))
        key = "#define CONFIG_ASYNC_TX_DMA 1"
        expected = "CONFIG_ASYNC_TX_DMA=y" if side == "ON" else "# CONFIG_ASYNC_TX_DMA is not set"
        need(expected in (obj / ".config").read_text().splitlines(), "Kconfig " + side)
        ledger = replay(args.src, obj, args.out, side)
        need((key in ledger["switches"]) == (side == "ON"), "autoconf " + side)
        for field, value in ledger.items():
            need(old[field] == value, side + " drift " + field)
        actual["historical_config_pair"] = all(old[k] == v for k, v in actual.items())
        need(actual["historical_config_pair"], "unexpected build configuration " + side)
        if args.arm:
            units = arm(obj, side, args.out)
            dis = side + ".arm.txt"
            need(units == old["arm"], "ARM object/call drift " + side)
            need((args.out / dis).read_bytes() == (evidence / dis).read_bytes(), "selector " + side)
            actual["selector_sha256"] = checksum(args.out / dis)
            actual["arm_objects"] = {name: info["object_sha256"] for name, info in units.items()}
        tsv = args.out / (side + ".tsv")
        need(tsv.read_bytes() == (evidence / tsv.name).read_bytes(), "results " + side)
        entries = csv.DictReader(tsv.read_text().splitlines(), delimiter="\t")
        negatives = {row["case"]: row for row in entries if row["case"] in CASES}
        need(set(negatives) == set(CASES), "negative inventory")
        actual.update(negatives=negatives, cases=ledger["cases"], switches=ledger["switches"],
                      slices=len(ledger["slices"]), assembly_sha256=ledger["assembly_sha256"],
                      tsv_sha256=ledger["test_sha256"])
        summary["reports"][side] = actual
    return summary


if __name__ == "__main__":
    if not __debug__:
        raise ValueError("assertions required")
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("src", "off", "on", "out"):
        cli.add_argument(name, type=Path)
    cli.add_argument("--repo", type=Path, default=Path(__file__).resolve().parent)
    cli.add_argument("--arm", action="store_true", help="compare preprocessed excerpts and ARM objects too")
    args = cli.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    os.environ.update(LC_ALL="C", PYTHONDONTWRITEBYTECODE="1")
    with tempfile.TemporaryDirectory(dir=args.out.resolve()) as tmp:
        tempfile.tempdir = tmp
        os.environ["TMPDIR"] = tmp
        summary = compare(args, Path(tmp))
    (args.out / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
    print("NEGATIVE CONTROLS REPRODUCED. Synthetic ON failures remain open.")
