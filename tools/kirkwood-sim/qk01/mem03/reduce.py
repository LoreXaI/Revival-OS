# SPDX-License-Identifier: GPL-3.0-or-later
"""Summarize every cell, keeping worst cases and a separate matched QD1 control."""
from collections import defaultdict
import argparse
import csv
from itertools import product
from pathlib import Path
from statistics import median

from mem03.model import simulate
from mem03.sweep import COUNT, POLICIES, SCENARIOS, SHARES
from mem02.dma import contract as c
from ram.study import check

TEXT = {"profile","op","mode","policy","dispatch"}


def design():
    for profile,op,size,rotation,(dispatch,load,phase) in product(
            ("X0D","X1D"), c.OPS, c.SIZES, range(1,4), SCENARIOS):
        key = (profile,op,size,rotation,dispatch,load,phase)
        yield (*key, "cpu", 0, 0, 1, "serial")
        for mode,share,(depth,policy,pressure) in product(("dma0","dma1"), SHARES, POLICIES):
            yield (*key, mode,share,pressure,depth,policy)


def compare(row, cpu, qd1):
    check(cpu["period_ns"] == row["period_ns"] and row["reserved"] == row["depth"]
          and row["overlap_ns"] <= row["app_ns"] and row["retired"] <= COUNT,
          "unmatched work")
    speed = cpu["both_end_ns"]/row["both_end_ns"]
    horizon = COUNT * row["period_ns"]
    gain = row["app_ns"] - cpu["app_ns"]
    maintenance = row["work_end_ns"]/cpu["work_end_ns"]
    latency = row["app_p95"] - cpu["app_p95"]
    saved = cpu["cpu_work_ns"]-row["cpu_work_ns"]
    ok = (speed >= 1 and latency <= 0 and maintenance <= 1 and saved >= 0
          and row["missed"] <= cpu["missed"] and row["payload_B"] <= 2*c.MIB)
    return dict(pass_all=int(ok), speed_pct=100*(speed-1),
                vs_qd1_pct=100*(qd1["both_end_ns"]/row["both_end_ns"]-1),
                cpu_saved_pct=100*saved/horizon, service_gain_pct=100*gain/horizon,
                active_app_pct=100*row["overlap_ns"]/horizon,
                app_p95_delta_us=latency/1000, missed_delta=row["missed"]-cpu["missed"],
                maintenance_delay_pct=100*(maintenance-1),
                completed_delta=row["retired"]-cpu["retired"],
                peak_KiB=row["payload_B"]/1024)


def pairs(source, fast=False):
    fields = "profile op size rotation dispatch load phase mode share pressure depth policy".split()
    with source.open() as stream:
        for key, raw in zip(design(), csv.DictReader(stream), strict=True):
            row = {k:v if k in TEXT else int(v) for k,v in raw.items()}
            check(key == tuple(row[k] for k in fields), "absent, duplicated or shifted cell")
            if row["mode"] == "cpu":
                cpu = row
                if fast:
                    check(row["op"] in c.OPS, "control")
                    cpu = dict(row, **simulate(row["period_ns"], size=row["size"], count=COUNT,
                               load=row["load"], phase=row["phase"], dispatch=row["dispatch"],
                               cpu_scale=50, vectors=2 if row["op"]=="copy" else 4))
                continue
            if row["depth"] == 1:
                qd1 = row
            yield row, compare(row, cpu, qd1)


def summary(source, fast=False):
    groups = defaultdict(list)
    for row, metrics in pairs(source, fast):
        key = (row["op"],row["size"],row["depth"],row["policy"])
        groups[key].append(metrics)
        if not fast and row["load"] and row["dispatch"] == "fair" and row["size"] in (4096,16384):
            groups[(*key,row["share"],row["pressure"],row["load"])].append(metrics)
    for key, values in groups.items():
        out = dict(zip(("op","size_B","depth","policy"),key[:4]))
        out.update(share=key[4] if len(key)>4 else "all",
                   pressure=key[5] if len(key)>4 else "all",
                   load=key[6] if len(key)>4 else "all",
                   N=len(values), passed=sum(v["pass_all"] for v in values))
        for field in values[0]:
            if field == "pass_all":
                continue
            items = [v[field] for v in values]
            for label, fn in (("min",min),("med",median),("max",max)):
                out[field+"_"+label] = round(fn(items),4)
        yield out


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("series",type=Path)
    cli.add_argument("out",type=Path)
    cli.add_argument("--fast", action="store_true", help="halve only scalar service, keep releases fixed")
    args = cli.parse_args()
    rows = list(summary(args.series, args.fast))
    with args.out.open("x", encoding="ascii", newline="") as stream:
        writer = csv.DictWriter(stream, rows[0], delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
