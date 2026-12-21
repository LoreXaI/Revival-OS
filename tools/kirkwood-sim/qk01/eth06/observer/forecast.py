# SPDX-License-Identifier: GPL-3.0-or-later
"""Generate predictions without any historical GET rows. Compare only after sealing."""
from collections import defaultdict
from hashlib import sha256
from itertools import product
import json
from statistics import median
import sys
from .sweep import DESIGN, ARMS, PLAN, inputs

PIN = "4a57c92033d14ff752d6278b7f1d0b5d0401fc75a0d9951df8b53cd3bd6086bf"


def read(raw):
    if sha256(raw).hexdigest()!=PIN:
        raise ValueError("unsealed grid")
    for line,values in zip(raw.splitlines(),product(*DESIGN.values()),strict=True):
        case,metrics=json.loads(line)
        if case!=dict(zip(DESIGN,values,strict=True)):
            raise ValueError("grid order")
        yield case,metrics


def band(seq):
    a=sorted(seq)
    return [a[(len(a)*p-1)//100] for p in (10,50,90)]


def mad(seq):
    center=median(seq)
    return median(abs(x-center) for x in seq)


def phases(rows,arm):
    groups=defaultdict(list)
    for case,y in rows:
        if case["arm"]==arm:
            groups[tuple(v for k,v in sorted(case.items()) if k not in
                         ("health_phase_16ths","arm"))].append(y)
    if not groups or any(len(g)!=8 for g in groups.values()):
        raise ValueError("missing phase")
    return list(groups.values())


def summary(subset):
    compare={}
    spans={}
    fields=("elapsed_ns","gap45_ns","busy_ns","guard_ns","worker_ns","rate_MiB_s")
    for arm in ARMS:
        cells=phases(subset,arm)
        rows=[y for c in cells for y in c]
        if any(y["late_services"] for y in rows):
            raise ValueError("service delay needs separate accounting")
        spans[arm]=dict(n=len(rows),bands={k:band(r[k] for r in rows) for k in fields},
                        mad_bands={k:band(mad([r[k] for r in c]) for c in cells)
                                   for k in fields})
        if arm=="shell":
            original=cells
            continue
        def contrasts(a,b):
            return dict(
                speed_pct=100*(b["rate_MiB_s"]/a["rate_MiB_s"]-1),
                busy_delta_ns=b["busy_ns"]-a["busy_ns"],
                gap_delta_ns=b["gap45_ns"]-a["gap45_ns"])
        diff=[contrasts(x,y) for g,h in zip(original,cells,strict=True)
              for x,y in zip(g,h,strict=True)]
        change=[mad([y["elapsed_ns"] for y in h])-mad([x["elapsed_ns"] for x in g])
                for g,h in zip(original,cells,strict=True)]
        compare[arm]=dict(versus_shell={k:band(z[k] for z in diff) for k in diff[0]},
                          mad_elapsed_delta_ns=band(change),
                          mad_lower_equal_higher=[sum(v<0 for v in change),change.count(0),
                                                  sum(v>0 for v in change)])
    return dict(observers=spans,contrasts=compare)


def report(raw):
    rows=list(read(raw))
    out={}
    for period in DESIGN["health_period_s"]:
        for dash in DESIGN["dashboard_ms_per_s"]:
            key=f"health{period}_dash{dash}"
            out[key]=summary([(x,y) for x,y in rows if x["health_period_s"]==period
                              and x["dashboard_ms_per_s"]==dash])
    return dict(schema="eth06-observer-prediction-v1",fit_allowed=False,
                grid_sha256=PIN,grid_count=len(rows),bands="p10,p50,p90 nearest rank",
                primary="health4_dash0",deployment_allowed=False,
                context="H3/S1 stock 49 MiB, RAM, no NFS, PC externally supervising",
                diagnostic_cells=out, anchors=inputs(),tolerances=PLAN["historical_check"])


if __name__=="__main__":
    print(json.dumps(report(sys.stdin.buffer.read()),indent=2,sort_keys=True,allow_nan=False))
