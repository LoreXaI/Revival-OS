"""Paired copybreak sweeps, no fit. Run in a separate directory or reuse checked shards."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from itertools import product
from pathlib import Path
from statistics import mean
from random import Random
import sys,json
import model,frag
from campaign import q,COSTS,CAPS,qualify,enc,digest,cost
from assess import write

PROFILES=("ack","upload","download","bidir","mixed")
THRESH=(0,64,96,128,192,256,384,512)
TAGS=("now","short","tail","group","slow")
CONFIG=[("R0",0,0),("R1",0,0)]+list(product(("full","half"),CAPS,THRESH))
MODES=("middle","optimistic","expensive")

def trace(i,j):
    rng=Random(17000000+100*i+j)
    life=j%5
    cap=(2048,320,192)[j//5]
    events=[]
    delays=[]
    t=0
    for p in range(16):
        limit,small,medium,tx=[(12,100,0,48),(50,4,4,3),(19,86,12,56),(43,38,12,30),
                              (12,80,20,20) if p<8 else (47,20,46,22)][i]
        count=rng.randint(1+limit//2,limit)
        data=[]
        for _ in range(count):
            u=rng.randrange(100)
            if u<small:
                n=rng.choice((60,60,64,66,74,78,80,96))
            elif u<small+medium:
                n=rng.choice((97,120,128,129,160,192,193,240,256,257,320,384,385,448,512,513))
            else:
                n=1514
            hold=rng.randint(30,300)*1000 if n<=96 else rng.randint(200,2800)*1000
            if life==0:
                hold=0
            elif life==2 and rng.randrange(8)==0:
                hold+=rng.randint(5,35)*1000000
            elif life==3:
                hold=(t//4000000+1)*4000000-t
            elif life==4:
                hold=rng.randint(10,30)*1000000
            data.append((n,hold,True,False))
        events.append((t,data))
        delays.append((1400+300*tx,17500 if i==4 and p%3==0 else 0))
        t+=1000000+rng.randrange(32000)
    params=dict(budget_pages=cap,horizon_ns=t,bulk_limit=64 if cap>=320 else 16,
                order=3 if cap>=320 else 0)
    return events,delays,params

def measure(events,delay,pars,v,n,b):
    half=v=="half"
    impl=("R4C" if b else "R4") if half else ("R3" if b else "R2") if v=="full" else v
    r=(frag if half else model).simulate(events,impl,n,copybreak=b,**pars)
    assert r["drained"]
    a={k:r[k] for k in ("peak_bytes","peak_pages","rest_bytes","rest_pages","end_held","max_deficit")}
    c={k:r["counts"][k]+r["after"][k] for k in r["counts"]}
    a.update({k:c[k] for k in ("packets","bytes","map","unmap","pages","alloc","copies","copy_bytes",
                               "reused","sync_cpu","sync_dev","drops","failures","publish","ring_full","copy_fallback")})
    assert c["packets"]+c["drops"]==sum(len(p) for t,p in events)
    a["errors"]=["service"] if c["drops"] or c["failures"] or c["map_errors"] or r["end_ring"]!=128 else []
    a["sync_cpu_B"]=c["sync_cpu_bytes"] if half else c["sync_cpu"]*1536 if v=="full" else c["unmap"]*1536
    a["sync_dev_B"]=c["sync_dev_bytes"] if half else c["sync_dev"]*1536 if v=="full" else c["map"]*1536
    for mode in MODES:
        def price(d):
            y=cost(d,"R2" if half else impl,"middle")
            if half and mode!="optimistic":
                # Separate assumption for per-fragment administration and larger syncs.
                y+=20*d["fragment_get"]+40*d["fragment_put"]+25*d["bias_drain"]
                y+=(220*d["sync_cpu"]+800*d["sync_dev"])//3
            if mode=="expensive":
                y+=2*d["copy_bytes"]+60*d.get("fragment_put",0)
            return y
        dur=[price(d)+tx+irq for d,(tx,irq) in zip(r["polls"],delay,strict=True)]
        finish=0
        latency=[]
        for (t,packets),elapsed in zip(events,dur,strict=True):
            finish=max(t,finish)+elapsed
            latency.extend([finish-t+250000]*len(packets))
        cpu=price(c)+sum(tx+irq for tx,irq in delay)
        a[mode]=dict(cpu=cpu,p95=q(dur,95),p99=q(dur,99),maximum=max(dur),rx=q(latency,99),
                     overload=max(finish,cpu-price(r["after"]))>pars["horizon_ns"])
    return a

def shard(args):
    root,i,code=args
    file=root/(PROFILES[i]+".json")
    if file.exists():
        d=json.loads(file.read_bytes())
        if d["code"]!=code or digest(enc(d["rows"]))!=d["hash"]:
            raise ValueError("unapproved shard")
        return d["hash"]
    rows=[]
    for j in range(15):
        events,delay,params=trace(i,j)
        sizes=sorted(set(f[0] for _,e in events for f in e))
        memo={}
        arms=[]
        duplicate_checked=False
        for v,n,b in CONFIG:
            choices=tuple(s for s in sizes if s<=b)
            token=(v,n,bool(b),choices)
            if token not in memo:
                a=measure(events,delay,params,v,n,b)
                base=arms[0] if arms else a
                a["exclude"]={k:qualify(a,base,k) for k in MODES}
                memo[token]=a
            elif not duplicate_checked:
                a=measure(events,delay,params,v,n,b)
                assert a=={k:w for k,w in memo[token].items() if k!="exclude"}
                duplicate_checked=True
            arms.append(memo[token])
        rows.append(dict(profile=PROFILES[i],life=TAGS[j%5],seed=17000000+100*i+j,params=params,
                         parent=digest(enc([events,delay])),executed=len(memo),control=int(duplicate_checked),arms=arms))
    payload=dict(code=code,hash=digest(enc(rows)),rows=rows)
    tmp=file.with_suffix(".partial")
    tmp.write_bytes(enc(payload))
    tmp.replace(file)
    return payload["hash"]


def table(rows):
    for group in ("all",*PROFILES,*TAGS):
        for k in MODES:
            base=[r for r in rows if group in ("all",r["life"],r["profile"]) and
                  not r["arms"][0]["exclude"][k] and not r["arms"][1]["exclude"][k]]
            if not base:
                continue
            for i,(v,n,b) in enumerate(CONFIG):
                ok=[r for r in base if not r["arms"][i]["errors"]]
                if not ok:
                    continue
                accepted=[r for r in ok if not r["arms"][i]["exclude"][k]]
                def pct(r):
                    return 100*(1-r["arms"][i][k]["cpu"]/r["arms"][1][k]["cpu"])
                def total(key):
                    return sum(r["arms"][i][key] for r in ok)
                def delta(field):
                    return max(r["arms"][i][field]-r["arms"][0][field] for r in ok)/1024
                reasons=Counter(s for r in base for s in r["arms"][i]["exclude"][k])
                frames=total("packets")
                yield dict(group=group,mode=k,geometry=v,cap=n,copy=b,base=len(base),completed=len(ok),
                           eligible=len(accepted),raw_pct=mean(map(pct,ok)),
                           eligible_pct=mean(map(pct,accepted)) if accepted else None,
                           worst_pct=min(map(pct,ok)),peak_delta_KiB=delta("peak_bytes"),
                           idle_delta_KiB=delta("rest_bytes"),copies=total("copies")/frames,
                           copied_B=total("copy_bytes")/frames,dev_B=total("sync_dev_B")/frames,
                           cpu_B=total("sync_cpu_B")/frames,maps=total("map")/frames,
                           excluded=" ".join(f"{e}={x}" for e,x in sorted(reasons.items())) or "-")

def summary(data):
    for group in ("all",*PROFILES,*TAGS):
        for k in MODES:
            for v in ("full","half"):
                rows=[r for r in data if group in ("all",r["life"],r["profile"]) and
                      not r["arms"][0]["exclude"][k] and not r["arms"][1]["exclude"][k]]
                if not rows:
                    continue
                # Causal upper bound is not implied. This oracle sees the complete trace.
                pool=[i for i,c in enumerate(CONFIG) if c[0]==v]
                eligible=lambda r,i:not r["arms"][i]["exclude"][k]
                gain=lambda r,i:100*(1-r["arms"][i][k]["cpu"]/r["arms"][1][k]["cpu"])
                covered=[i for i in pool if all(eligible(r,i) for r in rows)]
                best=max(covered+[1],key=lambda i:(mean(gain(r,i) for r in rows),-i))
                win=Counter()
                results=[]
                for r in rows:
                    i=max([1]+[x for x in pool if eligible(r,x)],key=lambda i:gain(r,i))
                    win[CONFIG[i][2] if i>1 else -1]+=1
                    results.append(gain(r,i))
                yield dict(group=group,mode=k,geometry=v,base=len(rows),universal=len(covered),
                           winner="/".join(map(str,CONFIG[best])),fixed_pct=mean(gain(r,best) for r in rows),
                           oracle_pct=mean(results),r1=win[-1],loan=win[0],copy=len(rows)-win[-1]-win[0])

def main(root,jobs):
    here=Path(__file__).parent
    paths=[here/n for n in ("campaign.py","hybrid.py","HYBRID.md","model/pages.py")]+sorted((here/"frag").glob("*.py"))
    code={str(p.relative_to(here)):digest(p.read_bytes()) for p in paths}
    root.mkdir(exist_ok=True,parents=True)
    with ProcessPoolExecutor(max_workers=jobs) as ex:
        hashes=list(ex.map(shard,[(root,i,code) for i in range(len(PROFILES))]))
    rows=[r for name in PROFILES for r in json.loads((root/(name+".json")).read_bytes())["rows"]]
    assert len(set(r["parent"] for r in rows))==len(rows)==75
    write(root/"matrix.tsv",table(rows))
    write(root/"summary.tsv",summary(rows))
    manifest=dict(origin="synthetic",level="pre-MEM-T0",selection="exploration",profiles=PROFILES,
                  arms=CONFIG,parents=len(rows),code=code,sha256=hashes,nominal=len(rows)*len(CONFIG),
                  controls=sum(r["control"] for r in rows),executed=sum(r["executed"] for r in rows),
                  tables={n:digest((root/n).read_bytes()) for n in ("matrix.tsv","summary.tsv")})
    (root/"manifest.json").write_text(json.dumps(manifest,sort_keys=True,indent=2)+"\n")

if __name__=="__main__":
    main(Path(sys.argv[1]),int(sys.argv[2]) if len(sys.argv)>2 else 2)
