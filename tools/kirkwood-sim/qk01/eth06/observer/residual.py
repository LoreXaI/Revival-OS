# SPDX-License-Identifier: GPL-3.0-or-later
"""SYS-01. Attribute combined-v1 and rerun its scheduler one cost at a time."""
import argparse
import csv
from itertools import product
import json
from multiprocessing import Pool
from pathlib import Path
from statistics import median

from . import combined as m
from .verify_combined import GRID, KEY, PRIMARY, PHASES, ARMS, CONTEXTS, band, key, read, require

# Disjoint cost knobs. The controller's timings, event counts per cycle,
# workload, four factors, and shared link rate are fixed.
OTHER = ("health", "irq-watch", "web", "thermal", "supervisor", "storage", "dashboard", "nfs")
FOREGROUND = ("tx_cpu", "worker_extra", "stack_base", "pressure_cpu",
              "tx_residual", "pressure_wait")
KNOBS = FOREGROUND + OTHER
CPU = FOREGROUND[:4] + OTHER
PATH = FOREGROUND + ("wire", "queue_cpu", "queue_link")
UNITS = 49 * m.MS


def ledger(anchors, ctx, r, trace):
    """CPU owners overlap the SMB critical path. Sum only within an axis."""
    p = m.PROFILES[ctx[-1]]
    ticks = r["cpu_ns"]
    extra = 49 * 80 * m.MS // 8
    stack = p["stack_ms"] * 49 * m.MS // 8
    residual = sum(anchors[f"tx{s}"][1]-anchors[f"tx{s}"][0] for s in m.SIZES)
    costs = {k: ticks.get(k, 0) for k in OTHER}
    costs.update(tx_cpu=ticks["worker"]-extra, worker_extra=extra,
                 stack_base=stack, pressure_cpu=ticks["stack"]-stack,
                 tx_residual=residual, pressure_wait=ctx[3]*p["stall_ms"]*49*m.MS//8,
                 wire=49*m.MIB*8, queue_link=trace["link_wait_ns"])
    costs["queue_cpu"] = r["elapsed_ns"]-sum(costs[k] for k in PATH if k != "queue_cpu")
    costs.update(idle=r["idle_ns"], busy=r["busy_ns"], elapsed=r["elapsed_ns"])
    require(min(costs.values()) >= 0 and sum(costs[k] for k in CPU) == costs["busy"], "CPU sum")
    require(sum(costs[k] for k in PATH) == costs["elapsed"] == costs["busy"]+costs["idle"], "path")
    require(costs["queue_cpu"] <= sum(costs[k] for k in OTHER), "CPU contention")
    waits = trace["queue_by_owner"]
    require(sum(waits.values()) == costs["queue_cpu"], "dispatch attribution")
    for owner in OTHER:
        require(0 <= waits.get(owner, 0) <= costs[owner], owner)
        costs["queue_"+owner] = waits.get(owner, 0)
    return costs


def perturb(anchors, ctx, arm, phase, knob, percent):
    require(knob in KNOBS and percent in (5, 10, 20), "invalid perturbation")
    return m.trial(anchors, ctx[:4], ctx[4], phase, arm, reduce=(knob, percent))


def contrast(rows, changed):
    speed = [100*(r["elapsed_ns"]/s["elapsed_ns"]-1) for r, s in zip(rows, changed)]
    low, middle, high = band(speed)
    def delta(k):
        return [s[k]-r[k] for r, s in zip(rows, changed)]
    return dict(p10_pct=low, p50_pct=middle, p90_pct=high,
                mean_pct=sum(speed)/len(speed), faster=sum(x>0 for x in speed),
                slower=sum(x<0 for x in speed),
                longer_gap=sum(x>0 for x in delta("max_gap_ns")),
                nfs4_less=sum(x<0 for x in delta("nfs_4s_MiB")),
                nfs4_delta_MiB=median(delta("nfs_4s_MiB")),
                delta_ms_per_MiB=median(delta("elapsed_ns"))/UNITS,
                delta_cpu_ms_per_MiB=median(delta("busy_ns"))/UNITS,
                delta_gap45_ms=median(delta("gap45_ns"))/m.MS,
                reaches_10=sum(s["slack10_ns"]>=0 for s in changed))


def run_cell(args):
    anchors, ctx, arm, rows = args
    samples = []
    for phase, r in zip(PHASES, rows):
        trace = {}
        replay = m.trial(anchors, ctx[:4], ctx[4], phase, arm, trace=trace)
        require(replay == r, "baseline mismatch")
        samples.append(ledger(anchors, ctx, r, trace))
    label = dict(zip(KEY + ("arm",), ctx + (arm,)))
    means = {k+"_ms_per_MiB":sum(c[k] for c in samples)/(8*UNITS) for k in samples[0]}
    effects = []
    for knob in KNOBS:
        for pct in ((5,10,20) if ctx == PRIMARY and arm in ("0000","1111") else (10,)):
            changed = [perturb(anchors, ctx, arm, i, knob, pct) for i in PHASES]
            effects.append(dict(**label, knob=knob, reduction_pct=pct, **contrast(rows, changed)))
    return {**label, **means}, effects


def write_csv(path, rows):
    with path.open("x", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({k:round(v, 8) if isinstance(v,float) else v for k,v in row.items()})


def analyze(path, out, jobs):
    raw = {}
    for line in read(path, GRID).splitlines():
        row = json.loads(line)
        raw[key(row), row["arm"], row["phase"]] = row["result"]
    anchors = m.anchors()
    cells = [(anchors,c,a,[raw[c,a,i] for i in PHASES]) for c,a in product(CONTEXTS,ARMS)]
    with Pool(jobs) as pool:
        result = pool.map(run_cell, cells, chunksize=4)
    budgets = [b for b,_ in result]
    effects = [e for _,es in result for e in es]
    require(len(budgets)==1152 and len(effects)==(1152+4)*len(KNOBS), "coverage")
    write_csv(out/"costs.csv", budgets)
    write_csv(out/"sensitivity.csv", effects)
    print(f"{len(raw)} exact baselines, {len(effects)*8} paired changes")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("grid", type=Path)
    cli.add_argument("out", type=Path)
    cli.add_argument("--jobs", type=int, choices=range(1,5), default=1)
    args = cli.parse_args()
    analyze(args.grid, args.out, args.jobs)
