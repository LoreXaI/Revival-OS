"""Paired attribution and sensitivity. No change to frozen gates or results."""
from collections import Counter
from statistics import mean,median
from pathlib import Path
import sys,json,csv
from assess import *
from panels import cohorts

def study(data):
    for k in COSTS:
        ref=valid(data,k)
        for v,n in CONFIGS:
            i=CONFIGS.index((v,n))
            def arm(r):
                return r["arms"][i]
            ok=[r for r in ref if not arm(r)["errors"]]
            why=Counter(e for r in ref for e in arm(r)["exclude"][k])
            eligible=[r for r in ref if not arm(r)["exclude"][k]]
            a=[arm(r) for r in ok]
            count=sum(x["packets"] for x in a)
            total=lambda name:sum(x[name] for x in a)
            # Ignore all changing costs except marginal price of a bulk page.
            # At q=0 a cold batch only pays its fixed call overhead, metadata,
            # DMA and page accounting. Each nonpool allocation stays full-price.
            def cpu(x,q):
                return x[k]["cpu"]-q*COSTS[k][0]*x["pages"] if v in ("R2","R2T") else x[k]["cpu"]
            def over_simple(q):
                return mean(100*(1-cpu(arm(r),q)/r["arms"][1][k]["cpu"]) for r in ok)
            def spread(r):
                return saving(r,i,k)
            yield dict(scale=k,series=v,capacity=n,complete=len(ok),eligible=len(eligible),
                       base=len(ref),simulated_mean=mean(map(spread,ok)),median=median(map(spread,ok)),
                       p05=sorted(map(spread,ok))[(len(ok)-1)//20],p95=sorted(map(spread,ok))[len(ok)*19//20],
                       per_frame_ns=total_cpu(a,k)/count,
                       versus_R1=over_simple(0),versus_R1_free_batch=over_simple(1) if v in ("R2","R2T") else None,
                       stack_mean=mean(x["little"]["avg_pool_in_stack"] for x in a),
                       map_per_frame=total("map")/count,unmap_per_frame=total("unmap")/count,
                       sync_dev_per_frame=total("sync_dev")/count,sync_cpu_per_frame=total("sync_cpu")/count,
                       alloc_per_frame=total("alloc")/count,reused_per_frame=total("reused")/count,
                       rest_delta_KiB=mean((arm(r)["rest_bytes"]-r["arms"][0]["rest_bytes"])/1024 for r in ok),
                       **{"skip_"+e:why[e] for e in ("service","work","peak_bytes","rest_bytes","p95","p99","maximum","rx","time")})

def total_cpu(arms,k):
    return sum(a[k]["cpu"] for a in arms)

def summarize(dest):
    with (dest/"interpolate.tsv").open() as f:
        rows=list(csv.DictReader(f,delimiter="\t"))
    for v in SERIES:
        for k in COSTS:
            group=[r for r in rows if r["scale"]==k and r["series"]==v]
            if group:
                yield dict(series=v,scale=k,sweeps=len(group),
                           rejected=sum(r["rejected"]=="True" for r in group),
                           **{key:mean(float(r[key]) for r in group) for key in ("mae_pt","regret_pt","fixed64_pt")})

def families(data):
    for fam,scale,base in cohorts(data):
        if not base:
            continue
        fixed=stable(base,[scale])
        robust=stable([r for r in data if fam=="all" or r["family"]==fam],COSTS,True)
        sizes={}
        for v in SERIES:
            sweep=[]
            for n in CAPS:
                i=CONFIGS.index((v,n))
                if all(not r["arms"][i]["exclude"][scale] for r in base):
                    sweep.append((mean(saving(r,i,scale) for r in base),n))
            sizes[v]=min((n for g,n in sweep if g>=max(sweep)[0]-.5),default=None)
        yield dict(family=fam,scale=scale,eligible=len(base),static=key(base[0]["arms"][fixed]),
                   minimax=key(base[0]["arms"][robust]),gain=mean(saving(r,fixed,scale) for r in base),
                   oracle=mean(saving(r,rank(r,scale),scale) for r in base),**sizes)

if __name__=="__main__":
    root=Path(sys.argv[1])
    rows=read(root,FAMILIES)
    write(root/"diagnosis.tsv",study(rows))
    write(root/"families.tsv",families(rows))
    write(root/"approximation.tsv",summarize(root))
