"""Remove assumed prices independently. Matched successful refills only."""
from assess import read,valid,write
from campaign import FAMILIES,COSTS
from statistics import mean
from pathlib import Path
import sys

def compare(data):
    for part in ("train","validation","test","all"):
        rows=[r for r in data if part=="all" or r["partition"]==part]
        for k,(_,_,_,ordinary,napi,*_) in COSTS.items():
            cases=valid(rows,k)
            for name,bh,meta in (("equal",0,0),("bh_only",30,0),("skb_only",0,ordinary-napi),
                                  ("frozen",30,ordinary-napi)):
                for overhead in ([0,5,30,120,165,200] if name=="frozen" else [0]):
                    values=[]
                    for r in cases:
                        old,new=r["arms"][:2]
                        ops=("alloc","pages","frag","skb","clones","map","unmap","sync_cpu","sync_dev",
                             "publish","attempts","packets","bytes","peak_bytes","rest_bytes")
                        assert all(old[i]==new[i] for i in ops) and not new["exclude"][k]
                        frames=old["packets"]
                        assert old["skb"]-old["clones"]==frames==old["frag"]==old["publish"]
                        price=30+ordinary-napi
                        assert old[k]["cpu"]-new[k]["cpu"]==price*frames
                        delta=(bh+meta-overhead)*frames
                        values.append(100*delta/old[k]["cpu"])
                    yield dict(partition=part,scale=k,traces=len(cases),case=name,bh_ns=bh,skb_ns=meta,
                               extra_R1_ns=overhead,net_ns_frame=bh+meta-overhead,mean_pct=mean(values),
                               worst_pct=min(values),best_pct=max(values))
if __name__=="__main__":
    root=Path(sys.argv[1])
    write(root/"ablation.tsv",compare(read(root,FAMILIES)))
