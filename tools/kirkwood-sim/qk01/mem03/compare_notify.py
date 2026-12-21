# SPDX-License-Identifier: GPL-3.0-or-later
"""Paired reductions. No selection on the second set of synthetic calendars."""
import argparse
import csv
import gzip
import json
from collections import defaultdict
from dataclasses import replace
from pathlib import Path
from statistics import median

from mem03.experiment import POLICIES, REFS, PERIOD, TICK, controls, design, name, stream
from ram.study import check


def passed(a, b):
    return (all(a[k] <= b[k] for k in ("both_end_ns","cpu_ns","work_end_ns","app_p95","missed"))
            and a["app_done"] >= b["app_done"] and a["payload_B"] <= 2*1024**2)


def stats(case, key, rows):
    p, a = POLICIES[key], rows[key]
    base = min(REFS, key=lambda k:(rows[k]["both_end_ns"],rows[k]["cpu_ns"],k))
    one, immediate, descriptor = controls(p)
    b, ref = rows[one], rows[base]
    stage = rows[descriptor] if p.collect else rows[immediate]
    n = a["callbacks"]
    check(n == len(stream(case).stripes) and not a["drained"], "incomplete comparison")
    # At the realized event counts, no extrapolation across changes in scheduling.
    fewer = b["wakes"] - a["wakes"]
    fixed = a["cpu_ns"]-a["wake_ns"]-a["private_ns"]
    units = n*(1-case["shared"]/100)+a["wakes"]*case["shared"]/100
    threshold = (a["cpu_ns"]-b["cpu_ns"]+b["wake_ns"]-a["wake_ns"])/fewer if fewer > 0 else None
    d = dict(case=case["id"], policy=key, best=base, ok=int(passed(a,b) and passed(a,ref)),
             vs_single=int(passed(a,b)), vs_best=int(passed(a,ref)),
             vs_scalar=int(passed(a,rows["scalar"])), vs_busy=int(passed(a,rows["busy"])),
             vs_fast=int(passed(a,rows["fast"])),
             improved=int(a["cpu_ns"] < b["cpu_ns"]), fewer=fewer,
             effective=round(n/a["turns"],5), per_wake=round(n/a["wakes"],5),
             stage_save_ns=stage["cpu_ns"]-a["cpu_ns"], irq_saved=stage["irqs"]-a["irqs"],
             stage_p95_ns=a["app_p95"]-stage["app_p95"],
             stage_end_ns=a["both_end_ns"]-stage["both_end_ns"],
             wake_min_ns=round(threshold,3) if threshold is not None else None,
             extra_max_ns=round((ref["cpu_ns"]-fixed)/units,3),
             speed_pct=round(100*(ref["both_end_ns"]/a["both_end_ns"]-1),5))
    for label, src in (("single",b),("best",ref)):
        for field in ("app_p95","cpu_ns","both_end_ns","work_end_ns","app_done","missed","retired"):
            d[label+"_"+field] = a[field]-src[field]
    return d


def write(folder, key, rows):
    rows = iter(rows)
    first = next(rows)
    with (folder/(key+".tsv")).open("x", encoding="ascii", newline="") as file:
        writer = csv.DictWriter(file, first, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerow(first)
        writer.writerows(rows)


def summary(key, rows):
    p = POLICIES[key]
    row = dict(policy=key, Q=p.q, B=p.batch, early=int(p.early), wait=p.wait,
               latch=int(p.collect), N=len(rows))
    for k in ("ok","vs_single","vs_best","vs_scalar","vs_busy","vs_fast","improved",
              "fewer","irq_saved","expired"):
        row[k] = sum(r[k] for r in rows)
    row["worse"] = sum(r["single_app_p95"] > 0 for r in rows)
    row["saved_no_p95_loss"] = sum(r["improved"] and r["single_app_p95"] <= 0 for r in rows)
    for k in ("cpu_s_GiB","app_p95","app_p99","pause","missed","app_done","app_left",
              "stripe_left","retired","payload_B","engine_ns","channel_wait","overlap_ns",
              "irqs","cleanups","peak_cleanup","callbacks","wakes","turns","peak_cpu","peak_q","peak_ready","peak_batch",
              "effective","per_wake","stage_save_ns","stage_p95_ns","stage_end_ns",
              "single_cpu_ns","single_app_p95","single_both_end_ns","best_cpu_ns",
              "best_app_p95","best_work_end_ns","best_both_end_ns","speed_pct",
              "extra_max_ns","wake_min_ns"):
        vals = [r[k] for r in rows if r[k] is not None]
        for tag, fn in (("min",min),("med",median),("max",max)):
            row[k+"_"+tag] = round(fn(vals),5) if vals else None
    return row


def frontier(rows):
    for r in rows:
        def dominates(o):
            diff = [o[k+"_med"]-r[k+"_med"] for k in ("cpu_s_GiB","app_p95")]
            return max(diff)<=0 and min(diff)<0
        r["front"] = int(not any(dominates(o) for o in rows))


def select(rows):
    winners = []
    for wait in (0, PERIOD, TICK):
        for latch in ((0,1) if wait != TICK else (0,)):
            group = [r for r in rows if r["B"] > 1 and r["wait"]==wait and r["latch"]==latch]
            best = min(group, key=lambda r:(-r["ok"],r["best_app_p95_max"],r["Q"],r["B"],r["policy"]))
            winners.append(best["policy"])
    # Pre-reserve diagnostic contrasts even when the ranking selects a
    # degenerate policy which can never see a second ready result.
    extra = ["desc-q2-held-b2-0", "desc-q2-early-b2-0", "desc-q2-held-b2-40000",
             "desc-q1-early-b2-40000", "latch-q2-held-b2-0", "desc-q2-early-b8-10000000"]
    return list(dict.fromkeys(winners+extra))


def reduce(source, folder, freeze=None):
    folder.mkdir()
    reserve = freeze is not None
    keys = list(POLICIES)
    if reserve:
        chosen = json.loads(freeze.read_text())["finalists"]
        keys = sorted({k for key in chosen for k in (key,*controls(POLICIES[key]))})
    loaded, idle, cases, slices = (defaultdict(list) for _ in range(4))
    with gzip.open(source, "rt", encoding="ascii") as data:
        for x, line in zip(design(reserve), data, strict=True):
            raw = json.loads(line)
            rows = raw["results"]
            check(x==raw["case"] and list(rows)==list(REFS)+keys, "unpaired case")
            group = loaded if x["load"] else idle
            for key in keys:
                if POLICIES[key].collect:
                    rows_key = name(replace(POLICIES[key],collect=False))
                    check(rows_key in rows, "missing incremental control")
                r = dict(**stats(x,key,rows), **rows[key])
                group[key].append(r)
                if x["load"]:
                    cases[x["id"]].append((r,x))
                    slices[key,x["shared"]].append(r)
    table = [summary(k, v) for k,v in loaded.items()]
    frontier(table)
    write(folder,"policies",table)
    write(folder,"idle",(summary(k,v) for k,v in idle.items()))
    if not reserve:
        chosen = select(table)
        (folder/"freeze.json").write_text(json.dumps(dict(finalists=chosen,
                robust=[r["policy"] for r in table if r["ok"]==r["N"] and r["improved"]]),
                indent=2)+"\n")
    def limits():
        for (k,f), values in slices.items():
            pos = [r["wake_min_ns"] for r in values if r["wake_min_ns"] is not None]
            yield dict(policy=k, shared=f,N=len(values),fewer_wakes=len(pos),
                       break_even_ns_med=median(pos) if pos else None,
                       improved=sum(r["improved"] for r in values),
                       extra_max_negative=sum(r["extra_max_ns"]<0 for r in values),
                       ok=sum(r["ok"] for r in values))
    write(folder,"limits",limits())
    def extremes():
        for k in chosen:
            for tag, fn, field in (("best_cpu",min,"single_cpu_ns"),("worst_p95",max,"single_app_p95"),
                                   ("worst_end",max,"single_both_end_ns")):
                point = fn(loaded[k],key=lambda r:r[field])
                yield dict(extreme=tag,**cases[point["case"]][0][1],**point)
    write(folder,"extremes",extremes())
    # Full per-scenario deltas for the frozen policies, local by default.
    write(folder,"pairs",(dict(**x,**r) for v in cases.values() for r,x in v if r["policy"] in chosen))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("raw",type=Path)
    cli.add_argument("out",type=Path)
    cli.add_argument("--freeze",type=Path)
    args = cli.parse_args()
    reduce(args.raw,args.out,args.freeze)
