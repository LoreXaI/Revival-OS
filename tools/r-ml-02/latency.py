"""Independent post-selection analysis. Never join PAIR issue and done by ordinal."""
from bisect import bisect_left as left
from collections import Counter
import gzip,json,sys
from pathlib import Path
from evaluate import check,one,pairs,FIELDS,sha,T,ORDERS,plan,dump,PINS

PLAIN=("again","small","peer","confirm","headroom","verify")
WORK=("work","shift","dispatch")
def matrix():
    for panel in PLAIN+("pace","compact","native","bounded")+WORK:
        for tag,order in ORDERS:
            if panel not in WORK and panel!="headroom" and tag!=("C4" if panel=="peer" else "LDMIA"): continue
            yield panel,tag,order

def extract(folder):
    for p,t,o in matrix():
        d=folder/f"{p}-{t}-{o}"
        hashes=json.loads((d/"end.json").read_text())
        check(all(sha(d/f)==hashes[f] for f in ("start.json","console")),"raw")
        text=(d/"console").read_text()
        markers=("NEGATIVE-ABI","NEGATIVE-SHA","FINISH rc=0","Pass 5:",f"VERIFIED {t} {o} raid1 2 1.0")
        check(all(text.count(k)==1 for k in markers),"receipt")
        records=[a.split() for a in text.splitlines() if a.split() and
                 a.split()[0] in FIELDS+["RET","EVENTS","E","OBS","PAIR","DEC"]]
        yield dict(name=d.name,hashes=hashes,meta=json.loads((d/"start.json").read_text()),records=records)

def intervals(ev,entry,exit):
    at=None
    for t,k,v in ev:
        if k==entry:
            check(at is None,"double switch")
            at=t
        elif k==exit and at is not None:
            yield at,t
            at=None

def diagnostic(block,result,panel,*,skip_first=False):
    def numbers(k):
        return [list(map(int,r[1:])) for r in block if r[0]==k]
    ev=numbers("E")
    obs,=numbers("OBS")
    check(numbers("EVENTS")==[[len(ev)]] and obs[1:3]==[1023]*2 and obs[-1]==0,"trace")
    check(all(a[0]<=b[0] for a,b in zip(ev,ev[1:])),"clock")
    def times(code):
        return [t for t,k,v in ev if k==code]
    pp=numbers("PAIR")
    check(len(pp)==1023 and len(times(14))==256-skip_first,"coverage")
    issue=[i for i,d,v in pp]
    done=[d for i,d,v in pp]
    check(sorted(issue)==issue and sorted(done)==done,"ordinal")
    def count(lst,a,b):
        return left(lst,b)-left(lst,a)
    def overlap(spans,a,b):
        return sum(max(0,min(b,y)-max(x,a)) for x,y in spans)
    worker=list(intervals(ev,33,32))
    prod=list(intervals(ev,3,2))
    changes=[(t,v) for t,k,v in ev if k==70]
    idle=[(a,b) for (a,x),(b,y) in zip(changes,changes[1:]) if x==4]
    check((panel not in WORK) or (worker and len(times(37))>900),"worker trace")
    check(len(times(35))==len(times(36)),"nap trace")
    lat=[(at,dt) for r in numbers("LAT") for at,dt in zip(r[1::2],r[2::2],strict=True)]
    ret=numbers("RET")
    check([r[0] for r in ret]==list(range(0,256,32)) and all(len(r)==33 for r in ret),"return")
    base=numbers("SPAN")[0][0]
    stamps=[t for t,k,v in ev]
    rows=[]
    for i,((at,dt),read) in enumerate(zip(lat,[v for r in ret for v in r[1:]],strict=True)):
        a=base+at
        b=a+dt
        if skip_first and i==0:
            check(a<obs[0]<=a+dt,"late observer")
            continue
        local=ev[left(stamps,a):left(stamps,a+read)]
        def hits(k):
            return [t for t,j,v in local if j==k]
        sub,=hits(14)
        ends=hits(15)
        check(len(ends)==2 and sub<=ends[0]<=ends[1]<=a+read<=b,"bio")
        wake=next((x for x in hits(11) if x>=ends[-1]),None)
        run=next((x for x in hits(13) if wake and x>=wake),None)
        detail=dict(index=i,at=at,ns=dt,to_submit=sub-a,bio=ends[-1]-sub,
            post=read+a-ends[-1],verify=dt-read,wake_to_run=run-wake if run else None,
            producer=overlap(prod,a,b),worker=overlap(worker,a,b) if panel in WORK else None,
            done=count(done,a,b),issue=count(issue,a,b))
        if panel=="dispatch":
            key,=[v for t,k,v in local if k==80]
            check(key>>24 in (16,32),"member")
            # bio_dev reports whole disk minor. rq->part reports synthetic partition 3.
            path=[(t,k) for t,k,v in local if 81<=k<=84 and v==key+(3<<24)]
            check([k for t,k in path]==[81,82,83,84],"command association")
            x,y,z,h=[t for t,k in path]
            check(sub<=x<=y<=z<=h<=ends[0],"command order")
            detail.update(md_to_driver=y-sub,driver=z-y,idle_in_driver=overlap(idle,y,z),
                          driver_to_end=ends[-1]-z)
        rows.append(detail)
    worst=max(rows,key=lambda x:x["ns"])
    check(worst["index"]==result["worst"],"worst")
    def stats(ranges):
        return dict(n=len(ranges),max_ns=max((b-a for a,b in ranges),default=None),
                    done_hist=dict(sorted(Counter(count(done,a,b) for a,b in ranges).items())),
                    done_covered=sum(count(done,a,b) for a,b in ranges))
    if panel in WORK:
        for row in rows:
            at=base+row["at"]
            last=[(t,k) for t,k,v in ev if t<at and k in (40,41,42,43)]
            row.update(last_wait_event=last[-1][1] if last else None,
                       since_wait_event_ns=at-last[-1][0] if last else None)
    info=dict(waits=obs[3],max_issue_10ms=max(count(issue,t,t+10000000) for t in issue),
        max_gap_ns=max(y-x for x,y in zip(issue,issue[1:])),producer=stats(prod),
        cond_producer=Counter(v for t,k,v in ev if k in (21,23)),worst=worst,
        slow=[x for x in rows if x["ns"]>=5000000],
        maxima={k:max((r[k] for r in rows if r[k] is not None),default=None)
                for k in rows[0] if k not in ("at","index","last_wait_event","since_wait_event_ns")})
    if panel in WORK:
        seq=[k for t,k,v in ev if k in (3,33)]
        info.update(worker=stats(worker),resumes=Counter(f"{a}-{b}" for a,b in zip(seq,seq[1:])),
            cond_worker=Counter(v for t,k,v in ev if k==34),naps=len(times(35)),
            worker_calls=len(times(37)),wait_durations_ns=[y-x for k in (40,42) for x,y in
                zip(times(k),times(k+1),strict=True)])
    return info

def report(inputs, panels=None):
    rows=[]
    programs={}
    for data,(p,t,o) in zip(inputs,matrix() if panels is None else panels,strict=True):
        check(data["name"]==f"{p}-{t}-{o}","name")
        m=data["meta"]
        pins=dict(PINS)
        if p not in ("again","pace","native"):
            name=("dispatch" if p=="dispatch" else "worker") if p in WORK else "small"
            if p in ("headroom","verify","bounded"): name="headroom"
            pins.update({f:h for h,f in (s.split() for s in (T/(name+".sha256")).read_text().splitlines())})
        check(m["tag"]==t and m["mode"]==o and m["case"]==["raid1",2,"1.0"] and
              m["boot"]["kernel"]==pins["arch/arm/boot/zImage"] and
              all(m["kit"][dst]==pins[t+ext] for dst,ext in (("raid1.ko",".ko"),("note",".note"))),"pins")
        trace=p not in PLAIN
        key="timeline" if trace else "measure"
        check(m["kit"][key]==programs.setdefault(key,m["kit"][key]),"reader")
        a=data["records"]
        ix=[i for i,r in enumerate(a) if r[0]=="POINT"]+[len(a)]
        todo=[v for v in plan("gate",t,o) if not trace or v[0] in "BD"]
        for (i,j),request in zip(zip(ix,ix[1:]),todo,strict=True):
            if p in ("native","shift"):
                request=(*request[:2],"late",*request[3:])
            lines=[v for v in a[i:j] if v[0] in FIELDS]
            result=one(lines,request,diagnostic=trace)
            check(not lines,"extra")
            check(result["balance"]==0,"requests")
            if trace:
                result["detail"]=diagnostic(a[i:j],result,p)
            rows.append(dict(panel=p,tag=t,order=o,**result))
    return dict(rows=rows,pairs=pairs([r for r in rows if r["panel"] in PLAIN]))

if __name__=="__main__":
    d=Path(sys.argv[1])
    path=d/"pause-samples.json.gz"
    if len(sys.argv)>2:
        with path.open("wb") as stream,gzip.GzipFile(filename="",mode="wb",fileobj=stream,mtime=0) as z:
            z.write(json.dumps(list(extract(Path(sys.argv[2]))),separators=(",",":")).encode())
    dump(d/"latency.json",report(json.loads(gzip.decompress(path.read_bytes()))))
