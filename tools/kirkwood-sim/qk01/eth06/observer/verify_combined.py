# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent SYS-01 grid replay and compact publication. No simulation or fit."""
import csv
from collections import Counter
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
from statistics import median
import sys

KEY = ("nfs", "dashboard", "disk", "pressure", "profile")
PHASES = range(1, 16, 2)
ARMS = tuple(f"{i:04b}" for i in range(16))
CONTEXTS = tuple(product(("solo", "cap8", "free"), (False, True),
                         ("spinning", "standby"), (False, True), ("null", "central", "high")))
PRIMARY = ("solo", False, "spinning", False, "central")
GRID = "39d712cfc99538723b86bf980431ad3981df02cf584008e714aa998ab3d34c2d"
SUMMARY = "8dd31c2a0ebf9076f4b7498fd42b4921891faabf9456aa9c7b4f88d1adc04268"


def require(condition, label):
    if not condition:
        raise ValueError(label)


def read(path, pin):
    data = path.read_bytes()
    require(sha256(data).hexdigest() == pin, path.name)
    return data


def key(row):
    return tuple(row[k] for k in KEY)


def balance(r):
    ticks = r["cpu_ns"]
    cpu = sum(ticks.values())
    elapsed = r["elapsed_ns"]
    require(min(ticks.values()) >= 0 and cpu == r["busy_ns"] and
            elapsed == cpu + r["idle_ns"] and elapsed >= cpu, "CPU")
    require(r["busy_ns_per_MiB"] == round(cpu/49) and
            r["rate_MiB_s"] == round(49e9/elapsed, 8), "denominator")
    t = r["completions_ns"]
    gaps = [b-a for a, b in zip(t, t[1:])]
    require(len(t) == 7 and min(gaps) > 0 and t[-1] == elapsed and
            r["gap45_ns"] == gaps[3] and r["max_gap_ns"] == max(gaps), "READ")
    require(sum(s for s, end in zip([8]*6+[1], t) if end <= 4e9) == r["smb_4s_MiB"]
            and 0 <= r["nfs_4s_MiB"] <= r["nfs_MiB"], "progress")


def band(values):
    require(len(values) == 8, "pairing")
    ordered = sorted(values)
    return [ordered[i] for i in (0, 3, 7)]


def compare(pairs, before, after):
    changes = Counter()
    pct = []
    for phase in PHASES:
        a, b = (pairs[arm, phase] for arm in (before, after))
        pct.append(100*(a["elapsed_ns"]/b["elapsed_ns"]-1))
        changes["faster"] += a["elapsed_ns"] > b["elapsed_ns"]
        changes["longer_gap"] += a["max_gap_ns"] < b["max_gap_ns"]
        changes["nfs4_less"] += a["nfs_4s_MiB"] > b["nfs_4s_MiB"]
    return dict(changes, speed_pct=band(pct))


def verify(folder, out):
    report = json.loads(read(folder/"summary.json", SUMMARY))
    require(report["grid_sha256"] == GRID, "summary link")
    grid = {ctx: {} for ctx in CONTEXTS}
    for line in read(folder/"grid.jsonl", GRID).splitlines():
        row = json.loads(line)
        bucket = grid[key(row)]
        slot = row["arm"], row["phase"]
        require(slot not in bucket, "duplicate")
        balance(row["result"])
        bucket[slot] = row["result"]
    groups = {key(r): r["arms"] for r in report["results"]}
    require(len(report["results"]) == len(groups) == 72, "contexts")
    table = []
    hits = Counter()
    for ctx, bucket in grid.items():
        require(set(bucket) == set(product(ARMS, PHASES)), "incomplete grid")
        for arm in ARMS:
            summary = groups[ctx][arm]
            rows = [bucket[arm, i] for i in PHASES]
            if ctx[-1] == "null":
                require(rows == [bucket["0000", i] for i in PHASES], "null gain")
            record = dict(zip(KEY + ("arm",), ctx + (arm,)))
            for metric, expected in summary["bands"].items():
                values = [r[metric] for r in rows]
                center = median(values)
                mad = median(abs(v-center) for v in values)
                require(band(values) == expected and mad == summary["mad"][metric], metric)
                record[metric+"_p50"] = expected[1]
                if metric in ("rate_MiB_s", "gap45_ns", "max_gap_ns", "busy_ns_per_MiB"):
                    record.update({metric+"_p10": expected[0], metric+"_p90": expected[2],
                                   metric+"_mad": mad})
            counts = compare(bucket, "0000", arm)
            ref = summary["versus_0000"]
            require(counts["speed_pct"] == ref["delta"]["speed_pct"] and
                    all(counts[k] == ref[k] for k in ("faster", "longer_gap", "nfs4_less")), "paired")
            record["paired_speed_pct_p50"] = counts["speed_pct"][1]
            record["at_least_10"] = sum(r["elapsed_ns"] <= 4_900_000_000 for r in rows)
            record["late"] = sum(bool(r["late_services"]) for r in rows)
            require(all(record[k] == summary[k] for k in ("late", "at_least_10")), "counts")
            hits[ctx[-1]] += record["at_least_10"]
            table.append(record)
    checks = dict(grid_sha256=GRID, summary_sha256=SUMMARY, rows=len(table)*8,
                  at_least_10_by_profile=hits, cases_per_profile=3072,
                  primary=dict(zip(KEY, PRIMARY)), pairs_per_comparison=8,
                  primary_changes={a+"_to_"+b: compare(grid[PRIMARY], a, b) for a, b in
                                   (("0000", "1111"), ("0010", "1111"), ("0011", "1111"),
                                    ("0011", "1011"), ("1011", "1111"), ("0010", "0011"))})
    with (out/"predictions.csv").open("x", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=table[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(table)
    with (out/"contrasts.json").open("x") as stream:
        json.dump(checks, stream, indent=2, sort_keys=True)
        stream.write("\n")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("verify_combined.py REPLAY_DIRECTORY OUTPUT_DIRECTORY")
    verify(*map(Path, sys.argv[1:]))
