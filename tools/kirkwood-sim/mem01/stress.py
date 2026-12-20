"""Descriptive falsification panels. Synthetic, distinct from campaign selection."""
from campaign import run,trace,COSTS,CONFIGS,qualify,CAPS,episode
from assess import write
from model import simulate
from pathlib import Path
import sys

def sensitivity():
    for k in (0,100,500,1000,2000,5000,10000,20000,50000):
        for size in (64,1514):
            for release in ("together","spread"):
                # 16 batches, 1 ms apart. Paired +/- offsets conserve total residence.
                events=[]
                for b in range(16):
                    data=[]
                    for j in range(32):
                        ns=k*1000
                        if release=="spread":
                            ns+=(-1 if j%2 else 1)*(j//2)*(ns//16)
                        data.append((size,ns,True,False))
                    events.append((b*1000000,data))
                case=({},events,[(1400,0,250000)]*len(events),dict(horizon_ns=17000000,budget_pages=1024))
                ref=run(case,"R0",0)
                for v,n in CONFIGS:
                    x=run(case,v,n)
                    gains={mode:100*(1-x[mode]["cpu"]/ref[mode]["cpu"]) for mode in COSTS}
                    yield dict(life_us=k,size=size,release=release,series=v,capacity=n,
                         eligible=not qualify(x,ref,"middle"),reused_pct=100*x["reused"]/x["packets"],
                         maps=x["map"],sync_cpu=x["sync_cpu"],sync_dev=x["sync_dev"],pages=x["pages"],
                         peak_delta=x["peak_bytes"]-ref["peak_bytes"],rest_delta=x["rest_bytes"]-ref["rest_bytes"],
                         **gains)

def limits():
    # Keep descriptor demand and arrival rate fixed. Vary only the grant ceiling.
    for family in (1,3,6):
        info,events,bg,params=trace(family,7)
        for limit in (144,160,192,224,256,320,512,1024):
            case=(info,events,bg,dict(params,budget_pages=limit))
            for v,n in [("R0",0),("R1",0),("R2",32),("R2",128),("R3",32)]:
                x=run(case,v,n)
                yield dict(family=info["family"],budget=limit,series=v,capacity=n,
                           **{key:x[key] for key in ("drops","packets","end_ring","failures","max_deficit",
                                                      "peak_bytes","peak_pages","rest_bytes","peak_mapped")})

def streams():
    # Two independent pools, separate ports or queues. Merge order is fixed.
    for v,n in [("R0",0),("R1",0),("R2",32),("R3",32)]:
        for i,j in [(0,2),(3,6),(1,4)]:
            data=[run(trace(index,8),v,n) for index in (i,j)]
            yield dict(first=i,second=j,series=v,capacity=n,rest_bytes=sum(r["rest_bytes"] for r in data),
                       peak_upper_bytes=sum(r["peak_bytes"] for r in data),
                       failures=sum(r["failures"] for r in data),
                       tags_disjoint=True)

if __name__=="__main__":
    root=Path(sys.argv[1])
    write(root/"lives.tsv",sensitivity())
    write(root/"limits.tsv",limits())
    write(root/"two-queues.tsv",streams())
