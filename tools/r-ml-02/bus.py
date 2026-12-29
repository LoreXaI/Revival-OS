"""Directional payload envelope. No inference of the actual MPS or wire timing."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
REV="b79d1630ad4456c58223d8be8f7c869d3c143759"
LANE=250000000/(1<<20)

def fetch():
    inputs={}
    for tag in ("REF","C4","LDMIA"):
        folder="v15" if tag=="LDMIA" else "v13"
        name=f"wiki/docs/testing/evidence/raid1-opt-01/{folder}/{tag}.json"
        data=subprocess.check_output(["git","show",REV+":"+name])
        raw=json.loads(data)
        def select(w):
            return dict(span=w["span_s"],logical=w["dose_MiB"],busy_ms=w["busy_ms"],
                        sectors=[m["read_sectors"] for m in w["members"]])
        inputs[tag]=dict(source=name,sha256=hashlib.sha256(data).hexdigest(),
                         total=select(raw["total"]),parts=list(map(select,raw["intervals"])))
    return inputs

def ceiling(payload,overhead,loss=0):
    return LANE*(1-loss)*payload/(payload+overhead)/2

def reduce(inputs):
    measured={}
    for name,r in inputs.items():
        t=r["total"]
        for k in ("span","logical","busy_ms"):
            if abs(t[k]-sum(it[k] for it in r["parts"]))>1e-5:
                raise ValueError(k)
        if [sum(m["sectors"][i] for m in r["parts"]) for i in range(2)]!=t["sectors"]:
            raise ValueError("sector balance")
        def payload(w):
            return sum(w["sectors"])/2048/w["span"]
        q=payload(t)
        measured[name]=dict(physical=q,logical=t["logical"]/t["span"],
            ddr_if_cold=q+2*t["logical"]/t["span"],cpu=t["busy_ms"]/t["logical"],
            share_pct=100*q/LANE,intervals=[payload(w) for w in r["parts"]])
    x=measured["LDMIA"]
    diff=measured["C4"]["cpu"]-x["cpu"]
    return dict(observed=measured,extra_points=100*diff/measured["REF"]["cpu"],
        residual=diff-(2.136-1.637),
        ddr=[dict(MT_s=mt,peak=mt*2e6/2**20,share_pct=100*x["ddr_if_cold"]/(mt*2e6/2**20))
             for mt in (533,640,711,800,1066)],
        envelope=[dict(payload=p,overhead=h,loss=loss,logical_limit=ceiling(p,h,loss),
                   share_pct=50*x["physical"]/ceiling(p,h,loss),
                   peak_interval_pct=50*max(x["intervals"])/ceiling(p,h,loss))
                  for p in (64,128,256) for h in (20,24,28) for loss in (0,.05)],
        targets=[dict(rate=s,cpu_budget_ms=1000/s,required_saving_pct=100*(1-1000/s/x["cpu"]),
                      minimum_mean_payload_at20B=40*s/(LANE-2*s))
                 for s in (80,85,90,95,100,110)])

if __name__=="__main__":
    data=fetch() if len(sys.argv)==1 else json.loads(Path(sys.argv[1]).read_text())["inputs"]
    print(json.dumps(dict(commit=REV,inputs=data,results=reduce(data)),sort_keys=True,indent=2))
