# SPDX-License-Identifier: GPL-3.0-or-later
"""Second reader and extra sectors. nearest rank, no synthetic observations."""
import hashlib
import json
from pathlib import Path
from statistics import median
import sys

PIN = "7570ad02f9c0ea57065d8c422c74633530bac3feaedb1623d429e442a58e4370"

def extract(source):
    raw = Path(source).read_bytes()
    if hashlib.sha256(raw).hexdigest() != PIN:
        raise ValueError("shifted.json")
    rows = []
    for ram, boot in sorted(json.loads(raw)["boots"].items()):
        for row in boot["rows"]:
            mode, order, op, n, prior, other = row["key"].split()
            if mode not in ("D","U","X","A","C") or op not in ("A","B"):
                continue
            left, right, *reuse = row["edges"]
            reads = row["reads"]
            rows.append(dict(ram=int(ram), key=row["key"], reads=reads,
                             read_ops=right["stat"][0]-left["stat"][0],
                             sectors=right["stat"][2]-left["stat"][2],
                             cold=left["pages"][1]==0,
                             shared_pages=right["pages"][0] if reuse else None,
                             reuse_sectors=reuse[0]["stat"][2]-right["stat"][2] if reuse else None))
    return rows

def metrics(row):
    mode, order, op, n, prior, other = row["key"].split()
    if not row["cold"]:
        raise ValueError("unexpected warm cache")
    nr = 2 if mode in ("D","U") else 1
    r = row["reads"][:nr]
    overlap = min(i["end_ns"] for i in r)-max(i["start_ns"] for i in r)
    if overlap <= 0 or len(r)!=nr or any(i["calls"]!=int(n)*8 for i in r):
        raise ValueError("read dose or overlap")
    dose = int(n)*nr
    span = max(i["end_ns"] for i in r)-min(i["start_ns"] for i in r)
    return dict(cpu_ms_MiB=sum(i["process_ns"] for i in r)/dose/1e6,
                rate_MiB_s=dose*1e9/span,read_ops=row["read_ops"],
                sectors=row["sectors"], extra_sectors=row["sectors"]-2048*int(n)*(1 if mode=="U" else nr))

def reduce(rows):
    by_key={(r["ram"],r["key"]):r for r in rows}
    out={}
    for mode in ("A","D","U","X"):
        pairs=[]
        for (ram,key),r in by_key.items():
            if not key.startswith(mode+" ") or " A " not in key:
                continue
            a=r
            b=by_key[ram,key.replace(" A "," B ")]
            pairs.append((a,b))
        if len(pairs)!=6:
            raise ValueError((mode,len(pairs)))
        results={}
        for i,op in enumerate(("A","B")):
            m=[metrics(p[i]) for p in pairs]
            results[op]={k:median(r[k] for r in m) for k in m[0]}
            if mode in ("D","U"):
                # 16 complete MiB per window: p95 equals max. Report pooled descriptive p95 too.
                peer=sorted(x for p in pairs for x in p[i]["reads"][1]["MiB_ns"])
                if len(peer)!=96:
                    raise ValueError("peer dose")
                results[op].update(peer_p95_96_ms=peer[91]/1e6,
                                   peer_max_96_ms=peer[-1]/1e6,
                                   peer_p95_per_window_ms=[max(p[i]["reads"][1]["MiB_ns"])/1e6 for p in pairs])
        out[mode]=results
        results["paired_pct"]={k:median(100*(metrics(b)[k]/metrics(a)[k]-1) for a,b in pairs)
                               for k in ("rate_MiB_s","cpu_ms_MiB","read_ops")}
        if mode in ("D","U"):
            p=[100*(max(b["reads"][1]["MiB_ns"])/max(a["reads"][1]["MiB_ns"])-1) for a,b in pairs]
            results["paired_pct"]["peer_p95"]=median(p)
            results["peer_worse"]=sum(x>0 for x in p)
    out["C"]={}
    for prior in (1,2):
        for op in ("A","B"):
            hot=[(r["ram"],r["shared_pages"],r["reuse_sectors"]) for r in rows
                 if r["key"].startswith("C ") and r["key"].split()[2]==op and int(r["key"].split()[4])==prior]
            out["C"][f"{op}{prior}"]=dict(count=len(hot),hits=sum(p==6144 for _,p,_ in hot),
                                               reread_sectors=sum(s for _,_,s in hot))
    return out

if __name__=="__main__":
    print(json.dumps(extract(sys.argv[1]),sort_keys=True,indent=2))
