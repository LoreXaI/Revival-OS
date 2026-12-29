#!/usr/bin/env python3
"""All phases on one time base. Logical work and physical device traffic stay separate."""
from pathlib import Path
import json
import sys
import re
from retro import require, describe, p95


def vector(line,key):
    fields=line.split()
    require(fields[0]==key,key)
    return list(map(int,fields[1:]))


def unpack(lines):
    _,policy,probing,lag,path,dose=lines[0].split()
    sample=int(probing)
    lag=int(lag)
    dose=int(dose)
    require(dose==130944 and len(lines)>=72,"array")
    def edge(j):
        cpu=vector(lines[j].replace(" cpu "," "),"EDGE")
        disk=[vector(lines[j+k],key) for k,key in enumerate(("B","C"),1)]
        require(len(cpu)==11 and all(len(v)==17 and v[8]==0 for v in disk),"device edge")
        return cpu,disk
    a,old=edge(1)
    b,new=edge(4)
    ramp,reader,done,polls,start,*initial=vector(lines[7],"END")
    require(0<reader<=done<=b[0]-a[0] and ramp<reader and len(initial)==8,"timeline")
    dt=[y-x for x,y in zip(a[1:],b[1:])]
    require(min(dt)>=0,"tick regression")
    busy=sum(dt[:3]+dt[5:8])
    rd=[y[2]-x[2] for x,y in zip(old,new)]
    actual=dose if policy!="off" else 0
    shared=path=="/tmp/data/payload"
    extra=16384 if shared else 0
    require(sum(rd)==2*actual+extra and min(rd)>=actual,"work")
    parts=[vector(s,"SL") for s in lines[8:72]]
    intervals=[s[1] for s in parts]
    progress=[]
    active=[]
    previous=ramp if lag or sample else 0
    for i,row in enumerate(parts):
        idx,t,r,v,state,probe,offset,flag,*d=row
        require(idx==i and flag in (0,1) and offset-previous==t and 0<=r+v<=t,"chunk")
        previous=offset
        active.append(flag)
        if sample and (i+1)%8==0:
            require(len(d)==8,"counter sample")
            total=sum(d[4*j+1]-old[j][2] for j in (0,1))
            logical=total-(i+1)*256*shared
            require(0<=logical<=2*actual,"traffic")
            progress.append(dict(index=i+1,offset_ns=offset,raid_physical_sectors=logical,
                                 ops=[d[4*j]-old[j][0] for j in (0,1)],inflight=d[3::4]))
        else:
            require(not d,"unexpected counters")
    require(previous==reader and active==sorted(active,reverse=True),"end")
    if actual:
        require(active[0],"no overlap")
    else:
        require(not any(active),"no maintenance")
    x=dict(policy=policy,probe=sample,lag_us=lag,path=path,
           wall_ms=done/1e6,reader_ms=sum(intervals)/1e6,start_ms=ramp/1e6,
           tick_delta=dt,busy=busy,reads=rd,polls=polls,overlap=sum(active),
           ops=[y[0]-x[0] for x,y in zip(old,new)],drain_ms=(done-reader)/1e6,
           stats_ns=describe(intervals),p95_ms=p95(intervals)/1e6)
    if actual:
        x.update(cpu_ms_MiB=busy*10*2048/dose,raid_MiB_s=dose/2048*1e9/done)
    if sample:
        x.update(progress=progress,share_done=progress[-1]["raid_physical_sectors"]/(2*actual) if actual else None,
                 before_reader_sectors=sum(initial[j*4+1]-old[j][2] for j in (0,1)))
        for j,k in enumerate(("read","verify","state","counter_time"),2):
            col=[s[j] for s in parts]
            x[k]=dict(ms=sum(col)/1e6,p95_ms=p95(col)/1e6,max_ms=max(col)/1e6)
        top=sorted(range(64),key=intervals.__getitem__,reverse=True)[:4]
        x["slow_ns"]=[[i+1,intervals[i],parts[i][2],parts[i][3],
                        parts[i-1][4] if i else 0,parts[i-1][5] if i else 0] for i in top]
    return x

def decisions(records,x,start,ready,finish):
    from collections import Counter
    rows=[vector(line,"DEC") for line in records]
    require(len(rows)<=512,"too many decisions")
    if not rows:
        raise ValueError("no decision")
    require(len({v[2] for v in rows})==1,"variable threshold")
    for t,active,depth,pending,decision in rows:
        require(start<=t<=start+round(x["wall_ms"]*1e6) and active%128==0 and
                decision in (0,1,2) and depth in (1,2,4,8) and pending in (0,1) and
                (active<depth*128)==(decision==0),"decision")
    def counts(serie):
        return dict(n=len(serie),early=sum(s[4]==0 for s in serie),
                    enter=sum(s[4]!=0 for s in serie),wait=sum(s[4]==2 for s in serie),
                    hist_blocks=dict(sorted(Counter(s[1]//128 for s in serie).items())))
    live=[s for s in rows if ready<s[0]<=finish]
    x["decision"]=dict(depth=rows[0][2],whole=counts(rows),during=counts(live),
                       with_io=counts([s for s in live if s[3]]))
    require(x["decision"]["whole"]["wait"]==x["md"]["drain_tests"],"wait count")

def peak(series,width):
    """Count in (t-width, t]. Sorted event list."""
    start=0
    best=0
    for end,t in enumerate(series):
        while series[start]<=t-width:
            start+=1
        best=max(best,end+1-start)
    return best


def traces(lines,x,start,parts):
    origin,n,m,waits,drains,reject=vector(lines[0],"OBS")
    require(n==m==1023 and len(lines)>=n+1 and not reject,"MD counts")
    calls,done,active=zip(*(vector(s,"PAIR") for s in lines[1:n+1]))
    require(all(b>=a for ts in (calls,done) for a,b in zip(ts,ts[1:])),"MD order")
    require(min(active)>=0 and max(active)<=4096 and all(not v%128 for v in active),"MD active")
    require(start<=origin<=calls[0] and done[-1]<=start+round(x["wall_ms"]*1e6),"joint clock")
    require(all(c<=d for c,d in zip(calls,done)),"cumulative completions")
    if x["policy"]=="carry" and x["limit_KiB_s"]==19968:
        require(waits>0,"pacing inactive")
    ready=start+round(x["start_ms"]*1e6)
    finish=start+parts[-1][6]
    from bisect import bisect_right
    marks=[bisect_right(done,ready)]+[bisect_right(done,start+row[6]) for row in parts]
    ts=[a for a in done if ready<a<=finish]
    x["md"]=dict(wait_count=waits,drain_tests=drains,
        peak_active_before_call=max(active)//128,
        mean_active_before_call=sum(active)/128/n,
        at_or_over_depth4=sum(v>=512 for v in active),
        issued_at_reader_end=bisect_right(calls,finish),
        completed_at_reader_end=marks[-1],completed_before_reader=marks[0],
        completed_per_eight=marks[8::8],
        completion_counts=[b-a for a,b in zip(marks,marks[1:])],
        within_reader_MiB_s=len(ts)*.0625*1e9/(finish-ready),
        read_physical_minus_completed_sectors=x["progress"][-1]["raid_physical_sectors"]-256*marks[-1],
        done_peak_10_20_100ms=[peak(done,v*1000000) for v in (10,20,100)],
        calls_peak_10_20_100ms=[peak(calls,v*1000000) for v in (10,20,100)],
        done_reader_peak_10_20_100ms=[peak(ts,v*1000000) for v in (10,20,100)],
        first_100ms=bisect_right(done,origin+100000000),
        last_done_ms=(done[-1]-start)/1e6,
        tail_ms=x["wall_ms"]-(done[-1]-start)/1e6)
    decisions(lines[n+1:],x,start,ready,finish)
    return x


def decode(raw):
    import base64
    import gzip
    require(raw.count("RECORD-BEGIN")==raw.count("RECORD-END")==1,"records")
    body=raw.split("RECORD-BEGIN")[1].split("RECORD-END")[0]
    return gzip.decompress(base64.b64decode("".join(body.split()),validate=True)).decode().splitlines()


def phases(lines,plan):
    pos=[i for i,line in enumerate(lines) if line.startswith("RUN ")]+[len(lines)]
    require(len(pos)==len(plan)+1 and pos[0]==0,"matrix")
    rows=[]
    for a,b,(policy,limit,probe,delay,path,depth) in zip(pos[:-1],pos[1:],plan,strict=True):
        x=unpack(lines[a:b])
        require((policy,probe,delay,path)==(x["policy"],x["probe"],x["lag_us"],x["path"]),"phase")
        x["limit_KiB_s"]=limit
        x["depth"]=depth
        if probe and policy!="off":
            parts=[vector(l,"SL") for l in lines[a+8:a+72]]
            traces(lines[a+72:b],x,vector(lines[a+7],"END")[4],parts)
            require(x["decision"]["depth"]==depth,"wrong threshold")
        else:
            require(b-a==72,"probe off")
        rows.append(x)
    return rows


def load(folder,tag,mode):
    from experiment import design,base
    import hashlib
    end=json.loads((folder/"end.json").read_text())
    require(end=={n:base.sha(folder/n) for n in ("console","start.json")},"raw")
    start=json.loads((folder/"start.json").read_text())
    pins={s.split()[1]:s.split()[0] for s in (base.HERE/"modules.sha256").read_text().splitlines()}
    require((start["tag"],start["mode"])==(tag,mode),"identity")
    require(start["kit"]["raid1.ko"]==pins[tag+".ko"] and start["kit"]["note"]==pins[tag+".note"],"module")
    raw=(folder/"console").read_text()
    require(raw.count("FINISH rc=0")==1 and f"VERIFIED {tag} {mode} raid1 2 1.0" in raw,"guest")
    plan=design(mode)
    for i,r in enumerate(plan,1):
        require(raw.count(f"PHASE {i} "+" ".join(map(str,r))+"\n")==1,"phase count")
    return dict(tag=tag,mode=mode,receipts=end,boot=start["boot"],timeline=start["kit"]["timeline"],
                rows=phases(decode(raw),plan))


def cell(block,policy,probe,limit):
    found=[x for x in block["rows"] if (x["policy"],x["probe"],x["limit_KiB_s"])==(policy,probe,limit)
           and not x["lag_us"] and x["path"]=="/tmp/data/payload"]
    require(len(found)==1,"cell")
    return found[0]


def comparisons(boots):
    for group in (boots[:3],boots[3:][::-1]):
        ref=group[0]
        for tag,test in zip(("REF","C4","LDMIA"),group,strict=True):
            require(test["tag"]==tag,"order")
            for probe in (0,1):
                for a,b,policy,limit in (("native",200000,"native",200000),
                        ("native",16384,"native",16384),
                        ("native",16384,"carry",19968),
                        ("native",200000,"carry",79872)):
                    source=cell(ref,a,probe,b)
                    row=cell(test,policy,probe,limit)
                    speed=row["raid_MiB_s"]/source["raid_MiB_s"]
                    cost=row["busy"]/source["busy"]
                    p95ratio=row["p95_ms"]/source["p95_ms"]
                    duration=row["reader_ms"]/source["reader_ms"]
                    result=dict(order=ref["mode"],tag=tag,probe=probe,policy=policy,limit=limit,
                                cpu_saved_pct=100*(1-cost),raid_delta_pct=100*(speed-1),
                                p95_delta_pct=100*(p95ratio-1),reader_delta_pct=100*(duration-1),
                                rate_matched=abs(speed-1)<=.05,
                                passes=cost<=.95 and speed>=.95 and p95ratio<=1.05 and duration<=1.05)
                    if probe:
                        q,r=row["md"],source["md"]
                        result["reader_progress_delta_blocks"]=q["completed_at_reader_end"]-r["completed_at_reader_end"]
                        result["first_100ms_delta_blocks"]=q["first_100ms"]-r["first_100ms"]
                    yield result


def campaign(root):
    from experiment import base
    require(base.sha(root/"PLAN.md")==base.sha(Path(__file__).with_name("PLAN.md"))==
            "1f024f31b879f50e5f2c85573b56b02cf5816548b4b3b9f4d71d88947f52a007","freeze")
    boots=[load(root/mode/f"{i:02}-{tag}",tag,mode)
           for mode,order in [("forward",("REF","C4","LDMIA")),("reverse",("LDMIA","C4","REF"))]
           for i,tag in enumerate(order)]
    require(all(b["boot"]==boots[0]["boot"] and b["timeline"]==boots[0]["timeline"] for b in boots),"inputs")
    return dict(plan=base.sha(root/"PLAN.md"),boots=boots,contrasts=list(comparisons(boots)))


if __name__=="__main__":
    print(json.dumps(campaign(Path(sys.argv[1])),indent=2,sort_keys=True))
