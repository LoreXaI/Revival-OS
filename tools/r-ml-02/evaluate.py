"""Reduce whole boots. No label learned from individual I/O events."""
import json,sys
from pathlib import Path
from statistics import median
from transfer import plan,check,sha,PINS,T
from score import dump

PANELS=("main","phase","repeat")
ORDERS=(("C4","start"),("LDMIA","start"),("LDMIA","return"),("C4","return"))
SECTORS=130944
FIELDS="POINT BEGIN EDGE B C SPAN LAT GATES STATES YIELDS COUNTS".split()

def collect(root,panels=PANELS):
    result=[]
    for panel in panels:
        for tag,order in ORDERS:
            path=root/f"{panel}-{tag}-{order}"
            hashes=json.loads((path/"end.json").read_text())
            check(set(hashes)=={"console","start.json"} and
                  all(sha(path/k)==h for k,h in hashes.items()),"input digest")
            meta=json.loads((path/"start.json").read_text())
            text=(path/"console").read_text()
            markers=("NEGATIVE-ABI","NEGATIVE-SHA","FINISH rc=0","Pass 5:",
                     f"VERIFIED {tag} {order} raid1 2 1.0")
            check(all(text.count(k)==1 for k in markers),"guest receipt")
            lines=[s.split() for s in text.splitlines() if s.split() and s.split()[0] in FIELDS]
            result.append(dict(name=path.name,hashes=hashes,meta=meta,points=lines))
    return result

def one(lines,request,*,diagnostic=False):
    def get(label):
        check(bool(lines) and lines[0][0]==label,label)
        return lines.pop(0)[1:]
    def nums(label):
        return list(map(int,get(label)))
    def edge():
        t,cpu,*vals=get("EDGE")
        check(cpu=="cpu" and len(vals)==10,"cpu")
        return int(t),list(map(int,vals)),nums("B"),nums("C")
    label,limit,job,pool,mask=request
    check(get("POINT")==[label,str(limit),"(local)",job,str(pool),str(mask),"4"],"profile")
    check(get("BEGIN")==[job,str(SECTORS)],"dose")
    t0,*lo=edge()
    t1,*hi=edge()
    cpu,b,c=[[y-x for x,y in zip(u,v,strict=True)] for u,v in zip(lo,hi,strict=True)]
    check(len(b)==len(c)==17 and min(cpu+b[:8]+c[:8])>=0,"counters")
    start,u,p0,v,begin,last,x,p1,y,stop,live,polls=nums("SPAN")
    n={"solo":0,"short":64,"spread":64,"long":1024,"late":1024}[job]
    if diagnostic:
        check(job in ("long","late"),"diagnostic job")
        n=256
    check(t0<=start<=u<=v<=begin<=last<=x<=y<=stop<=t1 and stop>start,"time")
    check(live in (0,1) and 0<=polls<=12000,"state")
    check((begin-start>=125000000) if job=="late" else True,"phase")
    samples=[]
    for i in range(0,n,32):
        row=nums("LAT")
        check(len(row)==65 and row[0]==i,"deliveries")
        samples.extend(zip(row[1::2],row[2::2],strict=True))
    t=begin-start
    for at,dt in samples:
        check(at>=t and dt>0,"sequence")
        t=at+dt
    check(t==last-start,"last")
    gates=nums("GATES")
    states=[int(x) for v in get("STATES") for x in v.split(",")]
    calls,=nums("YIELDS")
    ac=list(map(int,get("COUNTS")[0].split(",")))
    check(len(gates)==30 and gates[0]==1023 and gates[3:7]==[0,130816,0,0]
          and gates[8]==n and not gates[9],"barriers")
    check(len(states)<512 and calls==sum((mask>>(z&31))&1 for z in states),"decisions")
    gaps=[(j>>5)-(i>>5) for i,j in zip(states,states[1:])]
    check(all(4<=v<=1023 for v in gaps),"distance")
    reserve=64 if pool else 32
    created=64 if pool else 1055
    check(len(ac)==20 and ac[:13]==[0,0,0,created,created,created,1023,reserve,0,reserve,1023,
                                     1023 if pool else 0,0] and 0<ac[13]<=32 and not any(ac[14:19])
          and ac[19]==(0 if pool else 1023),"pool")
    total=b[2]+c[2]
    check(min(b[2],c[2])>=SECTORS and total==2*SECTORS+256*n,"sector balance")
    check(lo[1][2]+lo[2][2]<=p0<=p1<=hi[1][2]+hi[2][2],"sector edges")
    active=(p1-p0-n*256)/2
    check(0<=active<=SECTORS,"progress")
    ticks=sum(cpu[:3]+cpu[5:8])
    wall=(stop-start)/1e6
    times=sorted(dt for at,dt in samples)
    def pct(q):
        return times[(n*q+99)//100-1]/1e6 if n else None
    return dict(label=label,job=job,limit=limit,ticks=ticks,cpu_ms_MiB=ticks*10*2048/SECTORS,
        total_ms=wall,rate=SECTORS/2048*1000/wall,app_ms=(last-begin)/1e6,
        start_offset_ms=(begin-start)/1e6,finish_ms=(last-start)/1e6 if n else None,
        app_rate=n/8*1e9/(last-begin) if n else None,
        overlap_MiB=active/2048 if n else None,live=live,
        overlap_rate=active/2048*1e9/(last-begin) if live and n else None,
        edge_cost_us=(v-u+y-x)/1000,p95=pct(95),p99=pct(99) if n>=1024 else None,
        maximum=pct(100),worst=next((i for i,(_,d) in enumerate(samples) if d==times[-1]),None),
        over5ms=sum(d>5000000 for d in times),over5ms_duration=sum(d for d in times if d>5000000)/1e6,
        ios=b[0]+c[0],merges=b[1]+c[1],balance=b[0]+c[0]+b[1]+c[1]-2046-n,
        physical_KiB=total/2/(b[0]+c[0]),drains=len(states),at4=gaps.count(4),calls=calls,
        pressure=gates[27],pending=gates[25],wait_ms=gates[2]/1e6,peak=ac[13],
        added_holding_MiB_ms_upper=8*wall if pool else 0)

def reduce(boots,panels=PANELS):
    rows=[]
    for boot,(panel,(tag,order)) in zip(boots,[(p,o) for p in panels for o in ORDERS],strict=True):
        check(boot["name"]==f"{panel}-{tag}-{order}","order")
        m=boot["meta"]
        check(m["case"]==["raid1",2,"1.0"] and (m["mode"],m["tag"])==(order,tag),"identity")
        check(m["boot"]==boots[0]["meta"]["boot"] and m["boot"]["kernel"]==PINS["arch/arm/boot/zImage"]
            and m["kit"]["note"]==PINS[tag+".note"] and m["kit"]["raid1.ko"]==PINS[tag+".ko"]
            and m["kit"]["measure"]==boots[0]["meta"]["kit"]["measure"],"kit")
        lines=list(boot["points"])
        for request in plan(panel,tag,order):
            rows.append(dict(panel=panel,tag=tag,order=order,**one(lines,request)))
        check(not lines,"extra records")
    return rows

METRICS="rate overlap_rate total_ms app_ms p95 maximum cpu_ms_MiB app_rate".split()

def pairs(rows):
    by={(r["panel"],r["tag"],r["order"],r["limit"],r["job"],r["label"]):r for r in rows}
    check(len(by)==len(rows),"duplicate")
    out=[]
    for (panel,tag,order,limit,job,label),r in by.items():
        for control,target in (("A","B"),("C","D"),("A","C"),("B","D"),("B","E"),("D","F"),
                               (label,label)):
            if target!=label or (control==target and tag!="LDMIA"):
                continue
            helper=control==target
            b=by.get((panel,"C4" if helper else tag,order,limit,job,control))
            if b is None:
                continue
            d={k:100*(r[k]/b[k]-1) for k in METRICS if b[k] and r[k] is not None}
            matched=(abs(d["rate"])<=3+1e-10 and (job=="solo" or abs(d.get("overlap_rate",999))<=3+1e-10))
            service=d["total_ms"]<=5+1e-10 and all(d.get(k,0)<=5+1e-10 for k in ("app_ms","p95")) and d.get("maximum",0)<=10+1e-10
            out.append(dict(panel=panel,tag=tag,order=order,limit=limit,job=job,
                pair=("helper-"+label if helper else target+"/"+control),pct=d,
                matched=matched if limit==16384 else None,
                service=service,cpu=d["cpu_ms_MiB"]<=-5+1e-10,
                continuity=job!="solo" and d.get("p95",0)<=-5+1e-10 and d["rate"]>=-5-1e-10))
    return out

if __name__=="__main__":
    path=Path(sys.argv[1])/"samples.json"
    if len(sys.argv)>2:
        dump(path,collect(Path(sys.argv[2])))
    rows=reduce(json.loads(path.read_text()))
    dump(path.with_name("results.json"),dict(rows=rows,pairs=pairs(rows)))
