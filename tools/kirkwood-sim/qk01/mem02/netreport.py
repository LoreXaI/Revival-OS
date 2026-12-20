# SPDX-License-Identifier: GPL-3.0-or-later
"""Summarize complete triplets only. Net costs include every operation inside TX."""
import argparse
from pathlib import Path
import json

from mem02 import netplan
from mem02.samba.net import check, dst24
from ram import study, cache_report


def validate(rows, offsets, phase):
    steps = dst24.plan()["steps"] if phase else netplan.plan(offsets)["steps"]
    if phase:
        study.check(offsets==[56]*7, "unexpected profile")
    study.check(type(rows) is list and len(rows)==len(steps), "incomplete net study")
    last = -1
    for step, row in zip(steps,rows,strict=True):
        (dst24 if phase else check).validate(step,row)
        study.check(row["start_ns"] >= last,"overlap")
        last = row["end_ns"] + row["verify_wall_ns"]


def compact(rows, offsets, phase=False):
    validate(rows,offsets,phase)
    origin = rows[0]["start_ns"]
    return dict(schema="mem02-net-dst24-v1" if phase else "mem02-net-v1", source_kind="physical",fit_allowed=False,
                offsets=offsets, rows=[dict(r,start_ns=r["start_ns"]-origin,
                                           end_ns=r["end_ns"]-origin) for r in rows])


def report(data):
    study.check(set(data)=={"schema","source_kind","fit_allowed","offsets","rows"} and
                data["schema"] in ("mem02-net-v1","mem02-net-dst24-v1") and data["source_kind"]=="physical"
                and data["fit_allowed"] is False,"net contract")
    rows = data["rows"]
    phase=data["schema"]=="mem02-net-dst24-v1"
    validate(rows,data["offsets"],phase)
    study.check(rows[0]["start_ns"]==0,"relative clock")
    full = rows if phase else rows[9:]
    arms = ("stock","direct") if phase else netplan.ARMS
    width=len(arms)
    triads = [{r["variant"]:r for r in full[i:i+width]} for i in range(0,len(full),width)]
    result = {}
    for arm in arms:
        sample = [g[arm] for g in triads]
        values = {k:cache_report.spread(r[k] for r in sample) for k in (
            "cpu_ns","wall_ns","held_ns","alloc_ns","free_ns","minflt","nivcsw",
            "usable_B","gather_B","blocks_mod64","user_us","system_us")}
        for field in ("used","heap"):
            values[field+"_delta_B"] = cache_report.spread(
                r[field+"_post_B"]-r[field+"_pre_B"] for r in sample)
        values["peak_delta_KiB"] = cache_report.spread(
            r["peak_post_kib"]-r["peak_pre_kib"] for r in sample)
        for k in ("cpu_ns","wall_ns","held_ns"):
            pairs = [(g["stock"][k],g[arm][k]) for g in triads]
            values["net_saving_"+k] = cache_report.spread(a-b for a,b in pairs)
            values["net_saving_"+k+"_pct"] = cache_report.spread(100*(a-b)/a for a,b in pairs)
            values["wins_"+k] = sum(b<a for a,b in pairs)
        result[arm] = values
    return dict(full=result,preliminary=len(rows)-len(full), fit_allowed=False,
                throughput_smb=None, cpu_host=None)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("input",type=Path)
    args=cli.parse_args()
    print(json.dumps(report(json.loads(args.input.read_text(),object_pairs_hook=study.unique)),
                     allow_nan=False,indent=2))
