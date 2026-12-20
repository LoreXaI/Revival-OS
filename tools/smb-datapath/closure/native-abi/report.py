#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Summarize bridge performance only within each clock and comparison type."""
from pathlib import Path
import argparse
import json
import sys

import export_h as h

sys.path.insert(0, str(h.HERE.parent))
import pairs
import reconcile
sys.path.pop(0)


def proof(row):
    summary = dict(tx=row["tx_profile"],status=row["status"])
    if row["status"]=="success":
        messages=row["native_messages"]
        wall,cpu=(sum(r[k] for r in messages) for k in ("wall_ns","thread_cpu_ns"))
        summary.update(thread_cpu_ns=cpu,wall_ns=wall,off_cpu_ns=wall-cpu,
                       cpu_ns_per_mib=cpu/16,client_span_ns=row["client_end_ns"]-row["client_start_ns"],
                       controls=row["control_records"],workspace_B=row["scratch_peak_bytes"],
                       transport_calls=[sum(r[k] for k in ("setup","accept","send","recv","close"))
                                        for r in messages],
                       each_direction_B=[r["cbc_B"]+r["ecb_B"] for r in messages])
    return summary


def screen(rows):
    observed=[]
    end=0
    for row in rows:
        observation = dict(run=row["run_id"],arm=row["closure"]["plan"]["arm"],status=row["status"])
        observed.append(observation)
        if row["status"]=="interrupted":
            continue
        reconcile.measured(row)
        h.require(end <= row["start_ns"],"overlap")
        end=row["end_ns"]
        if pairs.usable(row):
            observation["metrics"]=pairs.metrics(row)
    summary=dict(observations=observed,planned=4,unstarted=4-len(rows))
    if len(rows)!=4 or not all(pairs.usable(r) for r in (rows[0],rows[-1])):
        return summary
    first,last=(o["metrics"] for o in (observed[0],observed[-1]))
    drift=summary["drift"]=pairs.subtract(last,first)
    margins=summary["margins"]={k:max(abs(drift[k]),floor) if drift[k] is not None else None
                                for k,floor in pairs.FLOORS.items()}
    for o in observed[1:-1]:
        if "metrics" not in o:
            continue
        delta=[pairs.subtract(o["metrics"],v) for v in (first,last)]
        o["vs_opening"],o["vs_closing"]=delta
        o["outside_both"]={}
        for k,m in margins.items():
            values=[a[k] for a in delta]
            if m is None or None in values:
                result=None
            else:
                result=int(min(values)>m)-int(max(values)<-m)
            o["outside_both"][k]=result
    return summary


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder",nargs="+",type=Path)
    args=parser.parse_args()
    for folder in args.folder:
        rows=h.load(folder)
        info=screen(rows) if rows[0]["session_id"] in h.SCREENS else proof(rows[0])
        print(json.dumps(info,sort_keys=True,allow_nan=False))
