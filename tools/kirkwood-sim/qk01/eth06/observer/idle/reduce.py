# SPDX-License-Identifier: GPL-3.0-or-later
"""Private trace -> service accounting and anonymous phase replay for QK-01."""
from collections import Counter, defaultdict
from bisect import bisect_left
import hashlib
import json
from pathlib import Path
import re
import struct
import sys

from .matrix import CASES, GROUPS, FILTERS

NS=10**9
CUTS={"open":0,"s8":8,"s11":11,"s30":30,"s60":60,"close":300}
WINDOWS={"8":(0,8),"tail":(8,11),"30":(0,30),"60":(0,60),"300":(0,300)}
FIELDS=["processes","threads","exec","wake","switch_out","guest_runtime_ns"]
TARGETS={"revival-storage-events":"events","revival-storage-mainten":"maintenance",
         "revival-media":"media","revival-discovery":"discovery",
         "qcontrol-chassis":"pic","revival-web-tls":"tls"}

def require(ok,desc):
    if not ok:
        raise ValueError(desc)

def digest(blob):
    return hashlib.sha256(blob).hexdigest()

def analyze(folder,mask,detailed=False,*,fan_reads=False):
    """Default contract is the original ETH-06 archive. SYS-01 opts in explicitly."""
    require(type(fan_reads) is bool,"fan profile")
    console=(folder/"console").read_bytes()
    text=console.decode(errors="replace").replace("\r","")
    raw=(folder/"events").read_bytes()
    require(text.count("QK_IDLE_DONE")==1 and "Kernel panic" not in text,"shutdown")
    markers=[(label,int(t),int(total)) for label,t,total in
             re.findall(r"^MARK (\w+) (\d+) (\d+)$",text,re.M)]
    require([m[0] for m in markers]==list(CUTS),"markers")
    times={CUTS[k]:t for k,t,_ in markers}
    start=times[0]
    for sec,t in times.items():
        require(abs(t-start-sec*NS)<NS//10,"marker drift")
    roots={int(pid):label for label,pid in re.findall(r"^ROOT (\w+) (\d+)$",text,re.M)}
    expected={g for i,g in enumerate(GROUPS) if mask&(1<<i)}
    if "thermal" in expected:
        expected.discard("storage")
    require(set(roots.values())==expected and len(roots)==len(expected),"roots")
    births={}
    exits={}
    images=defaultdict(list)
    events=[]
    running={}
    last=0
    for t,val,p,code,buf in struct.iter_unpack("<QQII24s",raw):
        require(t>=last,"clock order")
        last=t
        tag=chr(code)
        require(tag in "FTWESX","event type")
        if tag in "FT":
            require(p not in births,"PID reuse")
            births[p]=(t,val,tag)
            running[p]=0
        if tag=="E":
            require(p==val,"thread exec identity")
            images[p].append(buf.partition(b"\0")[0].decode("ascii"))
        if tag=="X":
            exits[p]=(t,val)
        if tag=="S":
            previous=running.get(p,val)
            running[p]=val
            val-=previous
            require(val>=0,"runtime")
        if start<t<=times[300]:
            events.append((t,p,tag,val))
    require(last>=times[300] and roots.keys()<=births.keys(),"trace boundaries")
    for p in roots:
        require(p not in exits or exits[p][0]>times[300],f"early exit {roots[p]}")
    role=dict(roots)
    for p,(t,parent,tag) in births.items():
        if p in roots:
            continue
        label=role.get(parent,"other")
        for img in images[p]:
            if img=="revival-storage-health":
                label="cron_health" if label=="cron" else "storage"
            elif img in TARGETS:
                label=TARGETS[img]
        role[p]=label
    counts=defaultdict(Counter)
    invocations=defaultdict(Counter)
    wakes=defaultdict(list)
    for p,(birth,_,kind) in births.items():
        if birth<=start and (p not in exits or exits[p][0]>start):
            counts[role[p]][kind]+=1
    for t,p,tag,val in events:
        if tag=="W":
            wakes[role.get(p,"other"),p].append(t)
    for t,_,p,tag,buf in struct.iter_unpack("<QQII24s",raw):
        if tag==ord("E") and start<t<=times[300]:
            invocations[role.get(p,"other")][buf.partition(b"\0")[0].decode("ascii")]+=1
    metrics={}
    for key,(a,b) in WINDOWS.items():
        rows=defaultdict(lambda:[0]*len(FIELDS))
        for t,p,tag,val in events:
            if times[a]<t<=times[b] and tag!="X":
                row=rows[role.get(p,"other")]
                row["FTEWS".index(tag)]+=1
                if tag=="S":
                    row[5]+=val
        metrics[key]=dict(rows)
    totals={CUTS[label]:v for label,t,v in markers}
    for key,(a,b) in WINDOWS.items():
        require(sum(r[0]+r[1] for r in metrics[key].values())==totals[b]-totals[a],f"proc mismatch {key}")
    stats=Counter()
    for t,p,tag,v in events:
        if tag=="X" and images[p] and images[p][-1] in (*TARGETS,"revival-storage-health"):
            stats[images[p][-1]+"/"+str(v)]+=1
    data=dict(console_sha256=digest(console),trace_sha256=digest(raw),marker_ns=[t-start for _,t,_ in markers],
              creation_deltas=[v-totals[0] for _,_,v in markers],windows=metrics,exit_codes=stats)
    data["at_open_processes_threads"]={g:[v["F"],v["T"]] for g,v in counts.items()}
    if detailed:
        data["exec_by_service"]=invocations
        # Intervals within each TID. Never compute an interval across tasks.
        intervals=defaultdict(list)
        for (g,_),ts in wakes.items():
            intervals[g].extend(y-x for x,y in zip(ts,ts[1:]))
        data["wake_gap_ns"]={g:[len(xs),sorted(xs)[len(xs)//2],max(xs)]
                            for g,xs in intervals.items() if xs}
    if mask&1:
        require("BOUNDARY REVIVAL_PIC_EVENT read=sampled" in text,"PIC")
        require("BOUNDARY REVIVAL_THERMAL_CHECK observed fan-write=submitted sensor=ok" in text,"thermal")
        acts=[(int(t),v) for t,v in re.findall(r"^ACT (\d+) \d+ (\w+)$",text,re.M)]
        checkpoint,=[p for p in births if any(n.startswith("thermal-checkpoint") for n in images[p])]
        direct=[p for p,(_,parent,_) in births.items() if parent==checkpoint]
        def cmd(p):
            return images[p][-1] if images[p] else "-"
        starts=[births[p][0] for i,p in enumerate(direct) if i>=2 and cmd(p)=="cat"
                and [cmd(x) for x in direct[i-2:i]]==["mv","mv"]]
        ids=[p for p,(t,_,_) in births.items() if role[p] in ("thermal","pic") and start<t<=times[300]]
        tt=[births[p][0] for p in ids]
        cycles=[]
        for a,b in zip(starts,starts[1:]):
            if a<=start or b>times[300]:
                continue
            block=ids[bisect_left(tt,a):bisect_left(tt,b)]
            c=Counter(cmd(p) for p in block)
            counts={"cat":6,"mv":2,"qcontrol-chassis":1,"awk":1,"-":5}
            if c["readlink"]:
                counts.update(cat=14,readlink=4)
                counts["-"]=9
            if fan_reads:
                # Keep sync_action and the two rdN/state reads as single cat calls.
                counts["cat"] -= 9 if c["readlink"] else 3
            require(c==counts,f"thermal cycle {c}")
            pic,=[p for p in block if cmd(p)=="qcontrol-chassis"]
            require(images[pic]==["timeout","qcontrol-chassis"] and exits[pic][1]==0,"PIC path")
            at=births[pic][0]
            speed,=[v for t,v in acts if at<=t<exits[pic][0]]
            cycles.append([b-a,len(block),exits[pic][0]-at,speed])
        require(len(cycles)>40,"cycle coverage")
        data["cycles"]=cycles
    if detailed:
        bins=defaultdict(lambda:[0]*300)
        for t,p,tag,v in events:
            if tag in "FT":
                # Final marker jitter stays inside the last nominal second.
                bins[role.get(p,"other")][min((t-start)//NS,299)]+=1
        data["birth_bins"]=bins
    return data

def export(root,auto):
    cases={}
    for label, (mask,temp,shift) in CASES.items():
        path=root/label
        if not (path/"events").exists():
            raise ValueError(label)
        try:
            row=analyze(path,mask,label in ("full","full2","faster","hot","cool"))
        except Exception as err:
            raise ValueError(label) from err
        cases[label]=dict(mask=mask,mc=temp,shift=shift,filter=FILTERS.get(label,"all"),**row)
    for label in ("full","faster","only-web"):
        mask,temp,shift=CASES[label]
        row=analyze(auto/label,mask,True)
        require("tls" in row["windows"]["300"],"missing auto cycle")
        cases["auto-"+label]=dict(mask=mask,mc=temp,shift=shift,filter="all",**row)
    return dict(schema="eth06-idle-traces-v1",physical=False,fit_allowed=False,
                fields=FIELDS,groups=GROUPS,cases=cases)

if __name__=="__main__":
    print(json.dumps(export(Path(sys.argv[1]),Path(sys.argv[2])),sort_keys=True,separators=(",",":")))
