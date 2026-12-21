# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline prospective comparison, after independent guard equivalence review."""
from statistics import median
from .forecast import mad
from .sweep import ARMS, DESIGN

# Two halves with opposite order inside each triplet. Balance which instrument
# is central. Phase is a target relative to the next health sample at GET.
def schedule():
    phases=DESIGN["health_phase_16ths"]
    prefix=[]
    for i,p in enumerate(phases[:4]):
        order=ARMS[i%3:]+ARMS[:i%3]
        prefix.append((p,order))
    return prefix+[(16-p,order[::-1]) for p,order in reversed(prefix)]


def compare(rows):
    expected=[(p,a) for p,order in schedule() for a in order]
    if [(r["phase"],r["arm"]) for r in rows]!=expected:
        raise ValueError("no pooling, missing or shuffled trial")
    keys=("elapsed_ns","gap45_ns","busy_ns","worker_ns")
    for row in rows:
        if not all(row.get(k) is True for k in ("integrity","covered","same_profile","clock_verified")):
            raise ValueError("ineligible row")
        if not all(type(row.get(k)) is int and row[k]>0 for k in keys):
            raise ValueError("endpoints")
        if row["elapsed_ns"]<=row["gap45_ns"] or row["worker_ns"]>row["busy_ns"]:
            raise ValueError("interval")
    values={}
    for arm in ARMS:
        sel=[r for r in rows if r["arm"]==arm]
        rates=[49e9/r["elapsed_ns"] for r in sel]
        values[arm]=dict(rate_MiB_s=median(rates),median_ns={k:median(r[k] for r in sel) for k in keys},
                         mad_ns={k:mad([r[k] for r in sel]) for k in keys})
        if arm=="shell":
            ref=rates
        else:
            change=[100*(v/w-1) for v,w in zip(rates,ref,strict=True)]
            values[arm].update(speed_paired_pct=median(change),
                speed_order_pct=[median(change[:4]),median(change[4:])],
                mad_elapsed_delta_ns=values[arm]["mad_ns"]["elapsed_ns"]-
                values["shell"]["mad_ns"]["elapsed_ns"])
    return dict(observers=values,fit_allowed=False,authorization=False,promotion=False)


if __name__=="__main__":
    import json
    print(json.dumps(dict(schema="eth06-observer-order-v1",order=schedule(),authorized=False,
                     profile="4s health, 1s IRQ, isolated 49 MiB stock, no dashboard or NFS",
                     phase_unit="1/16 of health interval until next target",fit_allowed=False),
                     sort_keys=True,indent=2))
