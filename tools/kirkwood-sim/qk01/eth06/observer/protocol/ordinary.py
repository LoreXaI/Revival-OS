# SPDX-License-Identifier: GPL-3.0-or-later
"""Read only the closed F0 standby archive. Never load a runner or open a channel."""
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import sys

SEAL="0ac1ed9435f8635427e2c8cd8a8b1604c33d99e0f8172c38554238170fd28f01"
TICK=10**7
NS=10**9


def need(ok):
    if not ok:
        raise ValueError("invalid standby interval or source")


def summarize(points,cal):
    need(len(points)==4 and points[0]["lo"]==0 and points[0]["send"]==0)
    spans={}
    for i,p in enumerate(points):
        need(set(p)=={"lo","hi","send","reply","ticks","shell","tasks"})
        need(len(p["ticks"])==8 and len(p["shell"])==4)
        need(all(type(v) is int and v>=0 for v in [p["tasks"],p["lo"],p["hi"],p["send"],p["reply"],*p["ticks"],*p["shell"]]))
        need(0<=p["hi"]-p["lo"]<=TICK and 0<p["reply"]-p["send"]<=NS)
        if not i:
            continue
        a=points[i-1]
        lower=max(0,p["lo"]-a["hi"]-TICK)
        upper=p["hi"]-a["lo"]+TICK
        need(p["send"]>=a["reply"] and p["lo"]>=a["hi"])
        if not cal:
            expected=[0,1,8,3][i]*NS
            need(expected-10**8<=lower<=upper<=expected+10**8)
        cpu=[v-u for u,v in zip(a["ticks"],p["ticks"],strict=True)]
        sh=[v-u for u,v in zip(a["shell"],p["shell"],strict=True)]
        tasks=p["tasks"]-a["tasks"]
        need(min(cpu+sh+[tasks])>=0 and sh[2:]==[0,0])
        key=f"short_{i}" if cal else ["","warm","quiet","tail"][i]
        spans[key]=dict(lo_ns=lower,hi_ns=upper,system_ticks=cpu,shell_ticks=sh,
                        busy_ticks=sum(cpu)-cpu[3]-cpu[4]-cpu[7],task_creations=tasks)
    return spans


def archive(root):
    manifest=(root/"capture-02.SHA256SUMS").read_bytes()
    need(sha256(manifest).hexdigest()==SEAL)
    files={}
    for line in manifest.decode().splitlines():
        h,name=line.split("  ",1)
        p=root/name
        need(not p.is_symlink() and p.resolve().is_relative_to(root.resolve()) and name not in files)
        files[name]=p.read_bytes()
        need(sha256(files[name]).hexdigest()==h)
    need(len(files)==22)
    cases={}
    closed=json.loads(files["captured-02/closure.json"])
    need(closed["status"]=="complete" and closed["admission_recorded"] and len(closed["complete_cases"])==3)
    for name,suffix in zip(closed["complete_cases"],["cal-1","ord-1","cal-2"],strict=True):
        need(name=="eth06-f0-ordinary-standby-02-"+suffix)
        base="captured-02/"+name+"/"
        status=json.loads(files[base+"result.json"])
        need(status["postflight_verified"] and status["edge_verdict"]["edge_checks_verified"]
             and status["status"]=="complete" and status["points_sent"]==4 and not files[base+"stderr"])
        need(json.loads(files[base+"before.json"])["block_counters"]==json.loads(files[base+"after.json"])["block_counters"])
        lines=files[base+"stdout"].decode().splitlines()
        start=lines.index("READY ordinary-v1")+1
        need(lines[start+4]=="edge after")
        measurement=json.loads(files[base+"measurement.json"])
        points=[]
        for i,line in enumerate(lines[start:start+4]):
            seq,lo,hi,*fields=line.split()
            lo,hi=(int(Decimal(v)*NS) for v in (lo,hi))
            ticks=list(map(int,fields))
            need(int(seq)==i and len(ticks)==15)
            if not i:
                anchor=ticks[9:11]
                t0=lo
                send0=measurement["points"][0]["send"]
            host=measurement["points"][i]
            need(ticks[9:11]==anchor==host["anchor"] and host["seq"]==i and host["lo"]==lo and host["hi"]==hi)
            need(host["ticks"]==ticks[:8] and host["forks"]==ticks[8] and host["self_ticks"]==ticks[11:])
            points.append(dict(lo=lo-t0, hi=hi-t0, ticks=[x-y for x,y in zip(ticks[:8],measurement["points"][0]["ticks"])],
                               shell=[x-y for x,y in zip(ticks[11:],measurement["points"][0]["self_ticks"])],
                               tasks=ticks[8]-measurement["points"][0]["forks"],send=host["send"]-send0,reply=host["reply"]-send0))
        need(summarize(points,suffix!="ord-1")==measurement["spans"])
        cases[suffix]=points
    return dict(schema="eth06-ordinary-standby-v1",capture_sha256=SEAL,fit_allowed=False,
                paired=False,timing_eligible=False,physical=True,tick_ns=TICK,cases=cases)


def report(data):
    need(data["capture_sha256"]==SEAL and not data["fit_allowed"] and not data["paired"]
         and not data["timing_eligible"] and data["tick_ns"]==TICK and data["physical"]
         and data["schema"]=="eth06-ordinary-standby-v1" and set(data["cases"])=={"cal-1","ord-1","cal-2"})
    return {name:summarize(points,name!="ord-1") for name,points in data["cases"].items()}


if __name__=="__main__":
    path=Path(sys.argv[1])
    obj=archive(path) if path.is_dir() else report(json.loads(path.read_bytes()))
    print(json.dumps(obj,sort_keys=True,indent=2))
