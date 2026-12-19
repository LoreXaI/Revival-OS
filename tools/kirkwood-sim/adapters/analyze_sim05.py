"""Recompute the K5 report from validated replay files. No fitting."""
import argparse
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
from statistics import median

from dataset.k5 import validate
from dataset.rules import decode


def distribution(numbers):
    values=list(numbers)
    if not values:
        return None
    return dict(n=len(values),low=min(values),median=median(values),high=max(values))


def report(path):
    meta=validate(path)
    with (path/"matrix.tsv").open() as f:
        rows=list(csv.DictReader(f,delimiter="\t"))
    with (path/"contrast.tsv").open() as f:
        contrasts=list(csv.DictReader(f,delimiter="\t"))
    static=[decode(line) for line in (path/"views/static.jsonl").read_bytes().splitlines()]
    stats={x["run"]["run_id"]:x for x in static}
    counts=Counter(x["verdict"] for x in static if x["run"]["source_kind"]=="simulated")
    def standard(row):
        return all(row[k]=="0" for k in ("mmio_ns","tail_ns","probe_ns","cpu_first")) and row["mask_pct"]=="50"

    focus={}
    for profile in ("mid","high"):
        for engine in ("atomic","timed"):
            for phase in ("80000","320000"):
                subset=[r for r in rows if r["workload"]=="phase" and standard(r) and r["engine"]==engine
                        and r["profile"]==profile and r["phase_ns"]==phase]
                group={}
                for stage in ("r4","c1","c2"):
                    stage_rows=[r for r in subset if r["stage"]==stage and r["status"]=="success"]
                    group[stage]={k:distribution(int(r[k]) for r in stage_rows)
                                  for k in ("cpu_ns","polls","irq_eth","rx_p95_ns","app_wait_p95_ns")}
                focus["-".join((engine,profile,phase))]=group
    sweep=defaultdict(list)
    for r in contrasts:
        if (r["engine"]=="timed" and r["workload"]=="phase" and r["metric"]=="cpu_ns"
                and standard(r) and int(r["phase_ns"]) not in (80000,320000)):
            sweep[r["profile"]].append([int(r[k]) if r[k] else None for k in
                ("phase_ns","c2_minus_c1_min","c2_minus_c1_median","c2_minus_c1_max")]+[r["c1_c2"]])
    shifts={}
    for engine in ("atomic","timed"):
        group=[r for r in rows if r["workload"]=="shift" and r["engine"]==engine and r["stage"]=="c2"]
        shifts[engine]={k:distribution(int(r[k]) for r in group) for k in ("cpu_ns","app_wait_ns")}
        waits={int(r["phase_ns"]):int(r["app_wait_ns"]) for r in group}
        shifts[engine]["delta_2000_60000_ns"]=waits[2000]-waits[60000]
    sample=next(r for r in rows if r["workload"]=="phase" and r["engine"]=="timed" and r["stage"]=="c2"
                and r["profile"]=="high" and r["phase_ns"]=="320000" and r["seed"]=="17" and standard(r))
    with (path/"poll.jsonl").open() as stream:
        first=next(p for p in map(decode,stream) if p["run_id"]==sample["run_id"] and p["decision_id"]=="d0")
    checks=defaultdict(list)
    for r in rows:
        if r["workload"] in ("hidden","censored"):
            checks[r["workload"]+"-"+r["stage"]].append(dict(seed=int(r["seed"]),status=r["status"],
                pending_rx=int(r["pending_rx"]),polls=int(r["polls"]),rx_p95_ns=int(r["rx_p95_ns"]) if r["rx_p95_ns"] else None))
    return dict(sources=meta["source_counts"],status=Counter(r["status"] for r in rows),
                pareto_eligible=sum(x["pareto"] is True for x in stats.values()),
                verdict=counts,contrast=focus,phase_ns_sweep=sweep,edge_first=first,
                shifts=shifts,backlog=checks)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("path",type=Path)
    print(json.dumps(report(cli.parse_args().path),indent=2,sort_keys=True))
