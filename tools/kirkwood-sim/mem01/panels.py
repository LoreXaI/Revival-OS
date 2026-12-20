"""Post-selection analyses, descriptive only. No test-time fitting."""
from statistics import mean,median
from pathlib import Path
import sys
from assess import *

def cohorts(data):
    for fam in ("all",*FAMILIES):
        for mode in COSTS:
            yield fam,mode,valid([r for r in data if fam=="all" or r["family"]==fam],mode)

def frontier(data):
    for fam,k,base in cohorts(data):
        if not base:
            continue
        scores=[]
        for i,(v,n) in enumerate(CONFIGS):
            arms=[r["arms"][i] for r in base]
            if any(a["exclude"][k] for a in arms):
                continue
            gain=mean(saving(r,i,k) for r in base)
            ram=max(r["arms"][i]["peak_bytes"]-r["arms"][0]["peak_bytes"] for r in base)/1024
            latency=max(a[k]["rx"] for a in arms)/1000
            scores.append((-gain,ram,latency,v,n))
        for loss,ram,lat,v,n in scores:
            dominated=any(a<=loss and b<=ram and c<=lat and (a,b,c)!=(loss,ram,lat)
                          for a,b,c,_,_ in scores)
            series=[s for s in scores if s[3]==v]
            best=min(s[0] for s in series)
            near=min(s[4] for s in series if s[0]<=best+.5)
            yield dict(family=fam,scale=k,base=len(base),series=v,capacity=n,
                       pct=-loss,peak_delta_KiB=ram,rx_us=lat,pareto=not dominated,
                       smallest_near=n==near,best_in_family=loss==min(scores)[0])

def marginal(data):
    for fam,k,base in cohorts(data):
        if not base:
            continue
        for v in SERIES:
            prev=None
            for n in CAPS:
                idx=CONFIGS.index((v,n))
                matched=[r for r in base if not r["arms"][idx]["errors"]]
                if not matched:
                    continue
                sums=lambda i,metric:sum(r["arms"][i][metric] for r in matched)
                saved_maps=sums(1,"map")-sums(idx,"map")
                saved_alloc=sums(1,"alloc")-sums(idx,"alloc")
                # Additional price per individual operation that would equalize cost against R1.
                delta=sum(r["arms"][idx][k]["cpu"]-r["arms"][1][k]["cpu"] for r in matched)
                pct=mean(saving(r,idx,k) for r in matched)
                ram=mean(r["arms"][idx]["peak_bytes"]-r["arms"][0]["peak_bytes"] for r in matched)/1024
                den=sums(idx,"packets")
                slope=None
                if prev and prev[0]==[r["parent"] for r in matched] and ram>prev[2]:
                    slope=(pct-prev[1])/(ram-prev[2])
                prev=([r["parent"] for r in matched],pct,ram)
                yield dict(family=fam,scale=k,series=v,capacity=n,complete=len(matched),base=len(base),
                           eligible=sum(not r["arms"][idx]["exclude"][k] for r in matched),
                           gain_pct=pct,delta_KiB=ram,extra_pt_KiB=slope,
                           maps_saved_frame=saved_maps/den,blocks_saved_frame=saved_alloc/den,
                           break_alloc_ns=max(0,COSTS[k][0]+delta/saved_alloc) if saved_alloc>0 else None,
                           break_map_ns=max(0,COSTS[k][5]+delta/saved_maps) if saved_maps>0 else None,
                           cpu_vs_R1_ns_frame=delta/den)

def interpolate(data):
    anchors=(8,32,96,160,512)
    for k in COSTS:
        for v in SERIES:
            for r in valid([r for r in data if r["partition"]=="test"],k):
                grid={n:CONFIGS.index((v,n)) for n in CAPS}
                # Compare shape on complete sweeps only. Apply gates separately.
                if any(r["arms"][i]["errors"] for i in grid.values()):
                    continue
                truth={n:saving(r,i,k) for n,i in grid.items()}
                pred={}
                for n in CAPS:
                    if n in anchors:
                        pred[n]=truth[n]
                    else:
                        l=max(a for a in anchors if a<n)
                        h=min(a for a in anchors if a>n)
                        pred[n]=truth[l]+(truth[h]-truth[l])*(n-l)/(h-l)
                pick=max(pred,key=pred.get)
                yield dict(family=r["family"],seed=r["seed"],scale=k,series=v,
                      mae_pt=mean(abs(truth[n]-pred[n]) for n in CAPS if n not in anchors),
                      regret_pt=max(truth.values())-truth[pick],fixed64_pt=max(truth.values())-truth[64],
                      selected=pick,rejected=bool(r["arms"][grid[pick]]["exclude"][k]))

if __name__=="__main__":
    root=Path(sys.argv[1])
    data=read(root,FAMILIES)
    for f in (frontier,marginal,interpolate):
        write(root/(f.__name__+".tsv"),f(data))
