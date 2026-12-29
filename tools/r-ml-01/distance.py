"""Trace events in the separate 64 MiB history experiment, plus retrospective v1."""
from collections import Counter
import json
from itertools import accumulate
from pathlib import Path
import sys
import witness
from boot import matrix
from score import check,dump
from reduce import reduce_cell


def progress(c):
    return [list(accumulate(j[3:],initial=c["origin"]+j[2]-sum(j[3:])))[1:] for j in c["JOB"]]


def samples(b,c):
    row=reduce_cell(b["size"],c,True)
    events=c["events"]
    origin,n,done,waits,drains,rejected=c["OBS"]
    check(n==done==1023 and not waits and not rejected and c["EVENTS"][0]<=16384,"loss")
    check(all(a[0]<=b[0] for a,b in zip(events,events[1:])),"clock")
    def of(k):
        return [(t,v) for t,e,v in events if e==k]
    def count(k,lo,hi):
        return sum(lo<t<=hi for t,_ in of(k))
    enter,resume,end,active=map(of,(5,6,7,80))
    calls,returns=of(81),of(82)
    check(len(enter)==len(active)==len(resume)==len(end)==drains==row["drains"],"drains")
    check([x for t,x in calls]==[x for t,x in returns]==row["positions"],"yield slots")
    check(len(of(85))==len(of(83))==len(of(84))==len(of(86))==
          (len(calls) if row["mask"]==31 else 0),"deferred")
    jobs=progress(c)
    actions=[]
    for j,(t,block) in enumerate(calls):
        stop=returns[j][0]
        a=dict(block=block,at_ns=t-c["origin"],elapsed_ns=stop-t,switches=count(2,t,stop))
        if row["mask"]==31:
            a.update(before=of(85)[j][1],after=of(83)[j][1],callback=of(84)[j][1],active=of(86)[j][1])
        actions.append(a)
    links=[]
    for i,packed in enumerate(c["STATES"][0]):
        pos,st=divmod(packed,32)
        t=resume[i][0]
        check(enter[i][1]==pos and enter[i][0]<=t<=end[i][0] and active[i][1]>=512,"window")
        if i+1==drains:
            break
        gap=enter[i+1][1]-pos
        check(gap>=4 and gap%2==0 and active[i+1][1]<=gap*128,"admission")
        hi=resume[i+1][0]
        issued=enter[i+1][0]
        links.append(dict(state=st,slot=pos,gap=gap,active_next=active[i+1][1],
            next_ns=hi-t,yields=count(81,t-1,issued),
            read_submits=count(14,t,issued),read_end=count(15,t,issued),
            unfinished=[job[-1]>t for job in jobs],
            progress=[sum(t<d<=hi for d in job) for job in jobs],
            by2=[sum(t<d<=t+2000000 for d in job) for job in jobs],
            by10=[sum(t<d<=t+10000000 for d in job) for job in jobs]))
    return dict(row,order=b["start"]["mode"],links=links,actions=actions)


def retrospective(boots):
    hist={}
    for b in boots:
        trace=witness.report(boots)
        for c in b["cells"]:
            k,_,_,m=c["params"]
            row,=[r for r in trace if r["order"]==b["start"]["mode"] and
                  r["mask"]==m and r["case"]==f"64-{k}-20-32"]
            jobs=progress(c)
            for x,y in zip(row["actions"],row["actions"][1:]):
                t=c["origin"]+x["at_ns"]
                if not all(job[-1]>t for job in jobs):
                    continue
                gap=y["slot"]-x["slot"]
                key=f'{k}/{x["state"]}/{x["yielded"]}/'+("4" if gap==4 else "other")
                h=hist.setdefault(key,Counter())
                h["n"]+=1
                h["switch"]+=x["switches"]>0
                for j,job in enumerate(jobs):
                    for tag,dt in (("2ms",2000000),("10ms",10000000),("next",y["at_ns"]-x["at_ns"])):
                        n=sum(t<d<=t+dt for d in job)
                        h[f"{j}_{tag}_hit"]+=n>0
                        h[f"{j}_{tag}_units"]+=n
    return hist


def report(out):
    boots=json.loads((out/"distance.json").read_text())
    check(len(boots)==2 and {b["start"]["mode"] for b in boots}=={"start","return"},"orders")
    rows=[]
    for b in boots:
        expected=matrix("distance",64)
        if b["start"]["mode"]=="return":
            expected.reverse()
        check([tuple(c["params"]) for c in b["cells"]]==expected and b["size"]==130944,"matrix")
        rows.extend(samples(b,c) for c in b["cells"])
    return dict(rows=rows,prior=retrospective(json.loads((out/"trace.json").read_text())))


if __name__=="__main__":
    out=Path(sys.argv[1])
    if len(sys.argv)>2:
        dump(out/"distance.json",[witness.collect(Path(d),True) for d in sys.argv[2:]])
    print(json.dumps(report(out),indent=2,sort_keys=True))
