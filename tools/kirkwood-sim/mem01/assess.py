"""Paired scoring. All percentage improvements use lower cost as better."""
from pathlib import Path
from statistics import mean
import csv, json, sys
from campaign import FAMILIES, CONFIGS, COSTS, SERIES, CAPS, identity, enc, digest

def key(a):
    return a["series"]+(f'-{a["cap"]}' if a["cap"] else '')

def read(dest,names):
    rows=[]
    for name in names:
        meta=json.loads((dest/(name+".json")).read_bytes())
        data=(dest/(name+".jsonl")).read_bytes()
        if digest(data)!=meta["sha256"] or identity()!=meta["code"]:
            raise ValueError("unapproved input")
        batch=list(map(json.loads,data.splitlines()))
        if len(batch)!=meta["episodes"]:
            raise ValueError("partial shard")
        for r in batch:
            if [(a["series"],a["cap"]) for a in r["arms"]]!=CONFIGS:
                raise ValueError("unpaired input")
        rows.extend(batch)
    if len(set(r["parent"] for r in rows))!=len(rows):
        raise ValueError("duplicate trace")
    return rows

def valid(rows,mode):
    return [r for r in rows if not r["arms"][0]["exclude"][mode]]

def saving(r,i,mode):
    a=r["arms"]
    return 100*(1-a[i][mode]["cpu"]/a[0][mode]["cpu"])

def rank(r,mode):
    return max((i for i,a in enumerate(r["arms"]) if not a["exclude"][mode]),
               key=lambda i:saving(r,i,mode))

def stable(rows,modes,robust=False):
    candidates=[]
    for i in range(len(CONFIGS)):
        pairs=[(r,k) for k in modes for r in valid(rows,k)]
        if not pairs or any(r["arms"][i]["exclude"][k] for r,k in pairs):
            continue
        scores=[saving(r,i,k) for r,k in pairs]
        candidates.append(((min if robust else mean)(scores),-i))
    if not candidates:
        raise ValueError("no valid reference")
    return -max(candidates)[1]

def compare(rows,mode,fixed):
    matched=valid(rows,mode)
    totals=[]
    ideal=[]
    extra=[]
    for r in matched:
        i=rank(r,mode)
        ideal.append(saving(r,i,mode))
        if not r["arms"][fixed]["exclude"][mode]:
            totals.append(saving(r,fixed,mode))
            extra.append(100*(1-r["arms"][i][mode]["cpu"]/r["arms"][fixed][mode]["cpu"]))
    return dict(n=len(rows),reference_ok=len(matched),fixed_ok=len(totals),
                fixed_pct=mean(totals) if totals else None,ideal_pct=mean(ideal) if ideal else None,
                extra_pct=mean(extra) if extra else None,worst_pct=min(totals,default=None))

def gate(rows):
    train=[r for r in rows if r["partition"]=="train"]
    validation=[r for r in rows if r["partition"]=="validation"]
    rec=dict(code=identity(),input=digest(enc(rows)),robust=stable(train,COSTS,True),modes={})
    for mode in COSTS:
        fixed=stable(train,[mode])
        rec["modes"][mode]=dict(i=fixed,name=key(train[0]["arms"][fixed]),
            train=compare(train,mode,fixed),validation=compare(validation,mode,fixed))
    rec["fit"]=all(d["extra_pct"] is not None and d["extra_pct"]>1 and d["fixed_ok"]==d["reference_ok"]
               for x in rec["modes"].values() for d in [x["train"],x["validation"]])
    return rec

def family_table(rows):
    for fam in ("all",*FAMILIES):
        selected=[r for r in rows if fam=="all" or r["family"]==fam]
        for mode in COSTS:
            cohort=valid(selected,mode)
            for i,(v,n) in enumerate(CONFIGS):
                pairs=[r for r in cohort if not r["arms"][i]["exclude"][mode]]
                arms=[r["arms"][i] for r in pairs]
                gain=[saving(r,i,mode) for r in pairs]
                out=dict(family=fam,scale=mode,series=v,capacity=n,n=len(selected),base=len(cohort),
                         eligible=len(pairs),gain=mean(gain) if gain else None,worst=min(gain,default=None))
                for k in ("peak_pages","peak_bytes","rest_bytes","rest_pages","rest_ptr","peak_refs",
                          "peak_mapped","rest_mapped","cache_peak","ptr_peak","max_deficit","failures","end_held"):
                    out[k]=max((r["arms"][i][k] for r in selected),default=None)
                for k in ("peak_bytes","rest_bytes"):
                    out["delta_"+k]=max((r["arms"][i][k]-r["arms"][0][k] for r in cohort),default=None)
                if arms:
                    packets=sum(a["packets"] for a in arms)
                    out.update(cpu_ns_frame=sum(a[mode]["cpu"] for a in arms)/packets,
                               cpu_ms_MiB=sum(a[mode]["cpu"] for a in arms)*1.048576/sum(a["bytes"] for a in arms))
                    for k in ("map","unmap","pages","alloc","frag","local","remote","ring_full","reused",
                              "sync_cpu","sync_dev","copies","publish","rejected"):
                        out[k+"_per_frame"]=sum(a[k] for a in arms)/packets
                    for k in ("p95","p99","maximum","rx"):
                        out[k+"_ns"]=max(a[mode][k] for a in arms)
                yield out

def write(path,rows):
    rows=list(rows)
    with path.open("w",newline="") as f:
        csvout=csv.DictWriter(f,fieldnames=rows[0],delimiter="\t",lineterminator="\n",restval="NA")
        csvout.writeheader()
        for row in rows:
            csvout.writerow({k:("NA" if v is None else round(v,6) if isinstance(v,float) else v)
                             for k,v in row.items()})

def main(dest,stage):
    dev=read(dest,FAMILIES[:10])
    rule=gate(dev)
    gatefile=dest/"gate.json"
    if stage=="dev":
        gatefile.write_bytes(enc(rule)+b"\n")
        print(rule["modes"],"fit",rule["fit"])
        return
    if stage!="test" or rule!=json.loads(gatefile.read_bytes()):
        raise ValueError("wrong gate")
    rows=read(dest,FAMILIES)
    test=[r for r in rows if r["partition"]=="test"]
    results={m:compare(test,m,v["i"]) for m,v in rule["modes"].items()}
    report=dict(test=results,rows=len(rows),runs=len(rows)*len(CONFIGS),robust=key(rows[0]["arms"][rule["robust"]]),
                dataset=digest(enc(rows)),analysis=digest(Path(__file__).read_bytes()))
    write(dest/"capacity.tsv",family_table(rows))
    (dest/"score.json").write_bytes(enc(report)+b"\n")
    print(report)

if __name__=="__main__":
    main(Path(sys.argv[1]),sys.argv[2])
