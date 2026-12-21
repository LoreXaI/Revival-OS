# SPDX-License-Identifier: GPL-3.0-or-later
"""Matched depth changes. Keep earlier service separate from drain speed."""
import argparse
import csv
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median

from mem03.reduce import pairs


def deltas(row, ref):
    speed = 100 * (ref["both_end_ns"] / row["both_end_ns"] - 1)
    latency = (row["app_p95"] - ref["app_p95"]) / 1000
    maintenance = 100 * (row["work_end_ns"] / ref["work_end_ns"] - 1)
    early = row["app_ns"] - ref["app_ns"]
    return dict(speed_pct=speed, p95_us=latency, finish_pct=maintenance,
                earlier_ns=early, faster=int(speed > 0),
                faster_less_app=int(speed > 0 and early < 0),
                faster_higher_p95=int(speed > 0 and latency > 0),
                faster_later_work=int(speed > 0 and maintenance > 0))


def summary(path):
    groups = defaultdict(list)
    for row, _ in pairs(path):
        # pairs validates the complete design order, including channel and share.
        if row["depth"] == 1:
            ref = row
        elif row["load"]:
            key = tuple(row[k] for k in ("op", "size", "depth", "policy", "pressure"))
            groups[key].append(deltas(row, ref))
    for key, group in groups.items():
        out = dict(zip(("op", "size_B", "depth", "policy", "pressure"), key))
        out["N"] = len(group)
        totals = Counter()
        for d in group:
            totals.update({k:v for k,v in d.items() if k.startswith("faster")})
        out.update(totals)
        for k in ("speed_pct", "p95_us", "finish_pct", "earlier_ns"):
            out[k+"_med"] = round(median(d[k] for d in group),4)
        yield out


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("series",type=Path)
    cli.add_argument("out",type=Path)
    args = cli.parse_args()
    rows = list(summary(args.series))
    with args.out.open("x", encoding="ascii", newline="") as stream:
        writer = csv.DictWriter(stream, rows[0], delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
