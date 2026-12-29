"""Instrumented holdout, never used to learn a rule."""
import json
from pathlib import Path
import sys
import re
from itertools import accumulate
from boot import matrix,script
from reduce import acquire,reduce_cell
from score import check,dump


def collect(path,distance=False):
    b=acquire(path,script("distance" if distance else "trace"),distance)
    chunks=(path/"console").read_text().split("\nCELL ")[1:]
    for c,text in zip(b["cells"],chunks,strict=True):
        c["origin"]=int(re.search("^ORIGIN ([0-9]+)",text,re.M)[1])
        c["events"]=[[int(x) for x in line.split()[1:]] for line in text.splitlines() if line.startswith("E ")]
        for label in ("OBS","EVENTS"):
            values,=re.findall(r"^"+label+r" ([ \d]+)$",text,re.M)
            c[label]=list(map(int,values.split()))
    return b


def report(boots):
    out=[]
    check(len(boots)==2 and {b["start"]["mode"] for b in boots}=={"start","return"} and all(b["size"]==130944 and b["start"]["tag"]=="C4" for b in boots),"trace sessions")
    for b in boots:
        expected=matrix("trace",64)
        if b["start"]["mode"]=="return":
            expected.reverse()
        check(expected==[tuple(c["params"]) for c in b["cells"]],"trace matrix")
        for c in b["cells"]:
            x=reduce_cell(b["size"],c)
            x["order"]=b["start"]["mode"]
            origin,n,done,waits,drains,rejected=c["OBS"]
            check(c["EVENTS"][0]<=16384 and n==done==1023 and not waits and not rejected and drains==x["drains"],"probe loss")
            times=[]
            events=c["events"]
            job_ends=[list(accumulate(j[3:],initial=j[2]-sum(j[3:]))) for j in c["JOB"]]
            # Start of CLOCK_MONOTONIC job intervals is not EDGE.
            # This marker was taken inside the worker, just before writing check.
            start=c["origin"]
            current=[]
            for t,k,v in events:
                if k==2:
                    if len(current)==2:
                        current[1][1]+=1
                    continue
                check(k==[5,6,7][len(current)],"sequence")
                current.append([t,0,v])
                if k==7:
                    enter,resume,release=current
                    check(start<=enter[0]<=resume[0]<=release[0],"order")
                    mask=c["STATES"][0][len(times)]
                    check(enter[2]==mask>>5,"slot")
                    time=resume[0]-start
                    times.append(dict(slot=enter[2],state=mask&31,at_ns=time,
                        drain_ns=resume[0]-enter[0],action_ns=release[0]-resume[0],
                        switches=resume[1],yielded=(x["mask"]>>(mask&31))&1,
                        completed=[sum(u<=time for u in ends[1:]) for ends in job_ends]))
                    current=[]
            check(not current and len(times)==drains,"count")
            x["actions"]=times
            out.append(x)
    return out


if __name__=="__main__":
    out=Path(sys.argv[1])
    if len(sys.argv)>2:
        boots=[collect(Path(p)) for p in sys.argv[2:]]
        dump(out/"trace.json",boots)
    print(json.dumps(report(json.loads((out/"trace.json").read_text())),indent=2,sort_keys=True))
