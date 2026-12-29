"""Verify boot receipts before parsing the bounded guest experiments."""
import json,sys,re
from pathlib import Path
from reduce import _digest
from score import check,dump

T=Path(__file__).parent
SPECS=('64-32','128-16','256-8','128-32','256-32')
R=4261281277

def receipt(p):
    name=p.name
    spec,mode=name.rsplit("-",1)
    h=json.loads((p/"end.json").read_bytes())
    for k in ("console","start.json"):
        check(_digest((p/k).read_bytes())==h[k],k)
    s=json.loads((p/"start.json").read_bytes())
    pins={k:v for v,k in (a.split() for a in (T/("light.sha256" if spec=="light" else "folio.sha256" if spec in ("equal","alloc","steady") else "pool.sha256" if spec=="pool" else "blocks.sha256")).read_text().splitlines())}
    if spec in ("pool","alloc","equal","steady","light"):
        spec="C4"
    check(s["kit"]["raid1.ko"]==pins[spec+".ko"] and s["kit"]["note"]==pins[spec+".note"]
          and s["boot"]["kernel"]==pins["arch/arm/boot/zImage"],"kit")
    text=(p/"console").read_text()
    for marker in ("FINISH rc=0","VERIFIED C4 "+mode+" raid1 2 1.0","Pass 5:","NEGATIVE-ABI","NEGATIVE-SHA"):
        check(text.count(marker)==(2 if mode=="functional" and marker=="Pass 5:" else 1),marker)
    return dict(name=name,hash=h,inputs=s),text

def collect(folder):
    seq=[]
    for spec in SPECS:
        for mode in ("start","return"):
            meta,text=receipt(folder/(spec+"-"+mode))
            check(re.search(r'payload: OK\s+1280\s+96\s+POINT',text),"limits")
            meta["points"]=[line.split() for line in text.splitlines() if
                line.split() and line.split()[0] in "POINT BEGIN EDGE B C RESULT READER GATES STATES YIELDS".split()]
            seq.append(meta)
    return seq

def read_phase(spec,mode,lines,timed=False):
    unit,depth=map(int,spec.split("-"))
    def get(label):
        row=lines.pop(0)
        check(row[0]==label,label)
        return row[1:]
    def nums(label):
        return list(map(int,get(label)))
    threshold,mask=nums("POINT")
    job,dose=get("BEGIN")
    dose=int(dose)
    mix=job=="mixed" or (timed and job=="spread")
    check((mix or job=="check") and dose==130944,"dose")
    def edge():
        t,cpu,*vals=get("EDGE")
        check(cpu=="cpu","clock")
        return [int(t),*map(int,vals)],nums("B"),nums("C")
    start=edge()
    stop=edge()
    cpu,b,c=[[y-x for x,y in zip(lo,hi,strict=True)] for lo,hi in zip(start,stop)]
    check(min(cpu+b[:8]+c[:8])>=0 and len(b)==len(c)==17,"stat")
    ticks=sum(cpu[1:4]+cpu[6:9])
    ns,done,worst,overlap,polls=nums("RESULT")
    reader=nums("READER") if mix else []
    check(overlap==len(reader)==64*mix and worst==max(reader,default=0) and (sum(reader)<=done if timed else sum(reader)==done) and done<=ns<=cpu[0],"job")
    g=nums("GATES")
    n=(dose+2*unit-1)//(2*unit)
    check(g[0]==n and g[3:5]==[0,(n-1)*unit*2] and g[8]==overlap,"barriers")
    states=[int(x) for v in get("STATES") for x in v.split(",")]
    y,=nums("YIELDS")
    check(y==sum((mask>>(i&31))&1 for i in states) and len(states)<512,"action")
    gap=[(j>>5)-(i>>5) for i,j in zip(states,states[1:])]
    check(all(i>=threshold for i in gap),"gap")
    check(b[2]+c[2]==2*dose+overlap*256 and min(b[2],c[2])>=dose,"read sectors")
    ios=b[0]+c[0]
    merges=b[1]+c[1]
    return dict(spec=spec,order=mode,unit=unit,depth=depth,threshold=threshold,mask=mask,job=job,
        cpu_ticks=ticks,ms=ns/1e6,rate=dose/2048*1e9/ns,cpu_ms_MiB=ticks*10*2048/dose,
        app_ms=done/1e6,p95=sorted(reader)[60]/1e6 if mix else None,max=worst/1e6,
        n=n,ios=ios,merges=merges,excess=ios+merges-2*n-overlap,
        B=b,C=c,KiB=(b[2]+c[2])/2/ios,drains=len(states),at4=gap.count(4),yields=y,waits=g[1])

def report(seq):
    check([s["name"] for s in seq]==[x+"-"+o for x in SPECS for o in ("start","return")],"order")
    rows=[]
    for s in seq:
        spec,mode=s["name"].rsplit("-",1)
        lines=list(s["points"])
        d=int(spec.split("-")[0])//16
        expected=[(4,0,"check")]+[(a,m,"mixed") for a in sorted({4,d}) for m in (0,R)]
        if mode=="return":
            expected.reverse()
        for p in expected:
            row=read_phase(spec,mode,lines)
            check(tuple(row[k] for k in ("threshold","mask","job"))==p,"matrix")
            rows.append(row)
        check(not lines,"extra")
    return rows

if __name__=="__main__":
    out=Path(sys.argv[1])/"block_samples.json"
    if len(sys.argv)>2:
        dump(out,collect(Path(sys.argv[2])))
    print(json.dumps(report(json.loads(out.read_text())),sort_keys=True,indent=2))
