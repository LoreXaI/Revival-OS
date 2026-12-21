# SPDX-License-Identifier: GPL-3.0-or-later
"""Retrospective check only. No ranking or retention of favorable parameters."""
from hashlib import sha256
from itertools import permutations
import json
from pathlib import Path
import sys
from .forecast import phases, read
from .sweep import PLAN
from mem03.closure.observer import load
from mem03.closure.stock import rate

FORECAST="4144f0701ff7430a1180d54d4432ccf33b8d5d5ac3884130452007fd2178a2c6"


def pair05():
    rows=load("aa.json")[8:10]
    out=[]
    for i,r in enumerate(rows,1):
        m=rate(r)
        if r["id"]!=f"m03c-solo-aa-05-{i}" or r["nas"]["delta"]["total_retrans"]:
            raise ValueError("pair identity")
        out.append(dict(elapsed_ns=m["elapsed_ns"],busy_ns=m["busy_ns"],
                        worker_ns=m["worker_busy_ns"],gap45_ns=r["sink"][4]-r["sink"][3]))
    return out


def evaluate(cells,observed):
    fields=PLAN["targets"]
    a,b=observed
    target={k:b[k]-a[k] for k in fields}
    counts=dict.fromkeys(fields+["joint","duration_and_gap","both_deltas","all_deltas","all_levels"],0)
    maxima=dict.fromkeys(fields,0)
    n=0
    for cell in cells:
        for x,y in permutations(cell,2):
            n+=1
            levels={}
            deltas={}
            for k in fields:
                maxima[k]=max(maxima[k],y[k]-x[k])
                levels[k]=10*abs(x[k]-a[k])<=a[k] and 10*abs(y[k]-b[k])<=b[k]
                deltas[k]=5*abs(y[k]-x[k]-target[k])<=max(500000000,abs(target[k]))
                counts[k]+=levels[k] and deltas[k]
            counts["duration_and_gap"]+=all(levels[k] and deltas[k] for k in ("elapsed_ns","gap45_ns"))
            counts["both_deltas"]+=deltas["elapsed_ns"] and deltas["gap45_ns"]
            counts["all_deltas"]+=all(deltas.values())
            counts["all_levels"]+=all(levels.values())
            counts["joint"]+=all(levels.values()) and all(deltas.values())
    return dict(ordered_pairs=n, matches=counts, max_delta_ns=maxima)


def report(raw,forecast):
    if sha256(forecast).hexdigest()!=FORECAST:
        raise ValueError("prediction drift")
    rows=list(read(raw))
    real=pair05()
    by_period={}
    for period in (2,4,8):
        active=[(x,y) for x,y in rows if x["dashboard_ms_per_s"] and
                x["health_period_s"]==period]
        by_period[str(period)]=evaluate(phases(active,"shell"),real)
    return dict(schema="eth06-observer-pair05-v1",pair=real,
                delta={k:real[1][k]-real[0][k] for k in real[0]},
                forecast_sha256=FORECAST,fit_allowed=False,causal=False,
                primary_health_period_s=4,shell_dashboard_active=by_period)


if __name__=="__main__":
    print(json.dumps(report(sys.stdin.buffer.read(),Path(sys.argv[1]).read_bytes()),
                     indent=2,sort_keys=True))
