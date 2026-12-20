# SPDX-License-Identifier: GPL-3.0-or-later
"""Fixed workloads and local reduction for the QK RAM experiment."""
import argparse
import json
from pathlib import Path
from statistics import median

MIB = 1 << 20
OPS = ("read", "copy", "write")
SIZES = (16, 256, 1024, 8192)


def plan():
    rows = []
    for r, sizes in enumerate((SIZES, SIZES[::-1], (1024, 16, 8192, 256)), 1):
        for size in sizes:
            # At any given footprint, each operation appears once in each position.
            for i in range(3):
                n = len(rows) % 12 + 1
                rows.append(dict(id=f"r{r}-{n:02}", operation=OPS[(r-1+i) % 3],
                                 size_KiB=size, total_MiB=32, seed=100*r+n))
    return dict(schema="qk-ram-plan-v1", steps=rows)


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def validate(step, row):
    keys = "size_KiB total_MiB seed passes logical_B traffic_B start_ns end_ns wall_ns cpu_ns minflt majflt nvcsw nivcsw".split()
    check(type(row) is dict and set(row) == set(keys + ["verified","schema","operation"]), "schema")
    check(row["schema"] == "qk-ram-v1" and row["verified"] is True, "probe failed")
    check(all(type(row[k]) is int and row[k] >= 0 for k in keys), "invalid counter")
    check(all(row[k] == step[k] for k in ("operation","size_KiB","total_MiB","seed")), "plan mismatch")
    check(row["logical_B"] == row["total_MiB"] * MIB == row["passes"]*row["size_KiB"]*1024,
          "payload balance")
    check(row["traffic_B"] == row["logical_B"]*(2 if row["operation"] == "copy" else 1),
          "traffic balance")
    check(row["end_ns"]-row["start_ns"] == row["wall_ns"] > 0 and row["cpu_ns"] > 0, "clock")
    check(not row["majflt"], "major fault inside timed window")


def reduce(rows, *, campaign=None):
    steps = (plan() if campaign is None else campaign)["steps"]
    check(isinstance(rows, list) and len(rows) == len(steps), "incomplete or excess run")
    groups = {}
    last = -1
    for step, row in zip(steps, rows):
        validate(step, row)
        check(row["start_ns"] >= last, "overlap or clock reversal")
        last = row["end_ns"]
        groups.setdefault((row["size_KiB"],row["operation"]), []).append(row)
    report = []
    for (size, op), group in sorted(groups.items()):
        rate = [r["total_MiB"]*1e9/r["wall_ns"] for r in group]
        report.append(dict(operation=op, size_KiB=size, n=len(group),
                           logical_MiB_s=round(median(rate),3),
                           range_MiB_s=[round(f(rate),3) for f in (min,max)],
                           logical_traffic_MiB_s=round(median(rate)*(2 if op == "copy" else 1),3),
                           cpu_ns_per_B=round(median(r["cpu_ns"]/r["logical_B"] for r in group),6),
                           cpu_ms_per_MiB=round(median(r["cpu_ns"]/r["total_MiB"]/1e6 for r in group),4),
                           faults=sum(r["minflt"] for r in group),
                           context_switches=sum(r["nvcsw"]+r["nivcsw"] for r in group)))
    return dict(schema="qk-ram-summary-v1", fit_allowed=False,
                measured_dram_MiB_s=None, cells=report)


def unique(pairs):
    check(len(dict(pairs)) == len(pairs), "duplicate JSON key")
    return dict(pairs)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("rows", type=Path, nargs="?", help="ordered probe JSONL, omit to print plan")
    args = cli.parse_args()
    result = plan() if args.rows is None else reduce([
        json.loads(line, object_pairs_hook=unique) for line in args.rows.read_text().splitlines()])
    print(json.dumps(result, indent=2, allow_nan=False))
