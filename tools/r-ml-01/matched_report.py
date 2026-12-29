from block_report import receipt,check,read_phase,dump,R
from matched import plan
from pathlib import Path
import json,sys


def collect(folder):
    boots=[]
    for group in ("equal","alloc","steady","light"):
        for mode in ("start","return"):
            meta,text=receipt(folder/(group+"-"+mode))
            meta["points"]=[s.split() for s in text.splitlines() if s.split() and s.split()[0]
                in "POINT PLAN BEGIN EDGE B C RESULT READER GATES STATES YIELDS COUNTS".split()]
            boots.append(meta)
    return boots


def report(boots):
    rows=[]
    check([b["name"] for b in boots]==[x+"-"+o for x in ("equal","alloc","steady","light") for o in ("start","return")],"order")
    for b in boots:
        suite,mode=b["name"].split("-")
        lines=list(b["points"])
        for limit,job,surplus,fol,mask in plan(suite,mode):
            check(lines.pop(1)==["PLAN",str(limit),job,str(surplus),str(fol)],"mode")
            first=lines.copy()
            r=read_phase("64-32",mode,lines,True)
            check((r["mask"],r["job"],r["threshold"])==(mask,job,4),"profile")
            if job!="check":
                values=next(a for a in first[:len(first)-len(lines)] if a[0]=="READER")
                t=list(map(int,values[1:]))
                check(len(t)==64,"reader length")
                r.update(read_ms=sum(t)/1e6,outside_ms=round(r["app_ms"]-sum(t)/1e6,6),
                         early_top4=sum(i<16 for i in sorted(range(64),key=t.__getitem__,reverse=True)[:4]),
                         first16_ms=sum(t[:16])/1e6,last48_ms=sum(t[16:])/1e6)
            key,values=lines.pop(0)
            check(key=="COUNTS","counters")
            (attempt,success,put,construct,created,destroyed,returned,at_close,resize_error,
             initial,asked,hit,fallback,peak,tries,large,small,release,forced,at_floor)=map(int,values.split(","))
            light=suite=="light"
            if light:
                check(attempt==success==put==tries==0,"per-page counters should be disabled")
            else:
                check(attempt>=success==put and success+16*large==created*64,"pages")
            check(
                  construct==created==destroyed and tries==large+small and release==large,"pool balance")
            check(asked==returned==1023 and 0<peak<=asked and initial==at_close==[32,64,64,40,36][surplus]
                  and not resize_error,"occupancy")
            check(created-initial+hit+fallback==asked and (surplus or not hit) and
                  tries==4*created*bool(fol) and forced==tries//2*int(fol==2),"source")
            check(0<=forced<=small and 0<=hit<=asked and 0<=at_floor<=asked and
                  (surplus not in (2,3,4) or hit+at_floor==asked),"preallocated")
            r.update(suite=suite,pool=surplus,folio=fol,limit=limit,initial_elements=initial,initial_pages=initial*64,
                     alloc_page_success=None if light else success,put_page_calls=None if light else put,folio_success=large,folio_fallback=small,
                     forced=forced,at_floor=at_floor,peak=peak,reuses=hit,reserve_fallback=fallback)
            rows.append(r)
        check(not lines,"extra")
    comparisons=[]
    for r in rows:
        if not (r["pool"] or r["folio"]):
            continue
        baseline,=[q for q in rows if q["pool"]==q["folio"]==0 and
                    all(q[k]==r[k] for k in ("suite","limit","job","order","mask"))]
        pct={k:round((r[k]/baseline[k]-1)*100,4) for k in
             ("cpu_ms_MiB","ms","rate","app_ms","p95","max","ios","drains") if baseline[k]}
        comparisons.append(dict(suite=r["suite"],order=r["order"],job=r["job"],mask=r["mask"],limit=r["limit"],
                pool=r["pool"],folio=r["folio"],changes_pct=pct,
                within3=abs(r["rate"]/baseline["rate"]-1)<=.03,
                passed=pct["cpu_ms_MiB"]<=-5 and all(pct.get(k,0)<=5 for k in ("app_ms","ms","p95"))
                and pct.get("max",0)<=10))
    return dict(rows=rows,comparisons=comparisons)


if __name__=="__main__":
    path=Path(sys.argv[1])/"matched_samples.json"
    if len(sys.argv)>2:
        dump(path,collect(Path(sys.argv[2])))
    print(json.dumps(report(json.loads(path.read_text())),indent=2,sort_keys=True))
