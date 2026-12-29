"""Measure original allocation pressure and a guarded, separate surplus."""
from block_report import receipt,check,read_phase,dump,R
from pathlib import Path
import json,sys


def collect(folder):
    boots=[]
    for mode in ("start","return"):
        meta,text=receipt(folder/("pool-"+mode))
        meta["points"]=[s.split() for s in text.splitlines() if s.split() and s.split()[0]
            in "POINT POOL BEGIN EDGE B C RESULT READER GATES STATES YIELDS COUNTS".split()]
        boots.append(meta)
    return boots


def report(boots):
    rows=[]
    check([b["name"] for b in boots]==["pool-start","pool-return"],"pair")
    for b in boots:
        mode=b["name"].split("-")[1]
        lines=list(b["points"])
        seq=[(a,b,c) for a in range(4) for b,c in [(0,"check"),(0,"mixed"),(R,"mixed")]]
        if mode=="return":
            seq.reverse()
        for i,m,j in seq:
            check(lines.pop(1)==["POOL",str(i)],"mode")
            r=read_phase("64-32",mode,lines)
            check((r["mask"],r["job"],r["threshold"])==(m,j,4),"profile")
            key,values=lines.pop(0)
            check(key=="COUNTS","counters")
            (attempt,success,put,construct,created,destroyed,returned,at_close,resize_error,
             initial,asked,hit,fallback,peak)=map(int,values.split(","))
            check(attempt==success==put==created*64 and construct==created==destroyed,"pool balance")
            check(asked==returned==1023 and 0<peak<=asked and initial==at_close==[32,64,64,40][i]
                  and not resize_error,"occupancy")
            check(created-initial+hit+fallback==asked and (i>=2 or not hit),"source")
            r.update(pool=i,initial_elements=initial,initial_pages=initial*64,
                     alloc_page_success=success,put_page_calls=put,hot_page_alloc=success-initial*64,
                     hot_pages_MiB=(success-initial*64)*2048/130944,
                     peak=peak,reuses=hit,reserve_fallback=fallback)
            rows.append(r)
        check(not lines,"extra")
    return rows

if __name__=="__main__":
    path=Path(sys.argv[1])/"pool_samples.json"
    if len(sys.argv)>2:
        dump(path,collect(Path(sys.argv[2])))
    print(json.dumps(report(json.loads(path.read_text())),indent=2,sort_keys=True))
