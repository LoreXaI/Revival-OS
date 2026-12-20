"""MEM-01 v1. One queue at fixed, synthetic poll boundaries."""
import argparse, hashlib, json
from concurrent.futures import ProcessPoolExecutor
from itertools import product
from pathlib import Path
from random import Random
from shutil import disk_usage
from model import simulate

HERE=Path(__file__).resolve().parent
CAPS=(8,16,32,64,96,128,160,256,512)
SERIES=("R2","R2T","R3")
CONFIGS=[("R0",0),("R1",0)]+list(product(SERIES,CAPS))
FAMILIES=("dashboard","smb-upload","nfs-upload","get-sw","get-cesa","torrent","raid-mix",
          "sftp","dlna","amule","failover","ingress-wave")
LIVES=(0,100,500,1000,2000,5000,10000,20000,50000)
# Assumed ns per operation. Boot and close are separate accounting domains.
# map/unmap excludes cache work. For a streaming legacy mapping model
# one cache operation each way. PP charges syncs separately.
COSTS={
    "cheap":(140,32,35,100,125,32,35,95,85,5),
    "middle":(460,95,125,235,145,100,90,220,160,3),
    "expensive":(920,185,210,310,175,270,240,385,335,2),
}
def cost(c,v,scale):
    alloc,page,frag,ordinary,napi,map_ns,unmap,cpu,device,copy=COSTS[scale]
    persistent=v in ("R2","R3")
    return (alloc*c["alloc"]+page*c["pages"]+frag*c["frag"]+90*c["free"]+
            (ordinary if v=="R0" else napi)*(c["skb"]-c["clones"])+ordinary*c["clones"]+
            (30 if v=="R0" else 0)*c["frag"]+map_ns*c["map"]+unmap*c["unmap"]+
            cpu*(c["sync_cpu"] if persistent else c["unmap"])+
            device*(c["sync_dev"] if persistent else c["map"])+
            85*c["publish"]+copy*c["copy_bytes"]+38*c["local"]+105*c["remote"]+
            44*c["ring_get"]+20*c["cache_get"]+165*c["bulk"]+78*c["ring_full"]+
            210*c["packets"]+45*c["attempts"])

def trace(i,j,pilot=False):
    family=FAMILIES[i]
    seed=(4100000 if pilot else 8200000)+1000*i+j
    rng=Random(seed)
    life=LIVES[(j+i)%len(LIVES)]
    profile=("free","tight","reclaim")[(j//3+i)%3]
    if i==11:
        profile="severe"
    budget={"free":1024,"tight":320,"reclaim":224,"severe":176}[profile]
    # TX load below is expressed as competing completed descriptors per poll.
    size,maxload,tx,period=[
        (180,5,8,5000),(1514,48,3,900),(1514,64,5,1050),
        (64,8,40,1200),(64,16,60,800),(800,32,22,900),
        (1370,42,38,1050),(1250,26,10,1700),(64,6,56,1800),
        (380,30,17,1000),(1300,52,30,1100),(1514,64,4,1250)][i]
    batches=[]
    interference=[]
    t=0
    for p in range(14):
        n=rng.randint(max(1,maxload//2),maxload)
        if i in (0,5,9,11) and p%4==0:
            n=max(1,n//5)
        if i==10 and p<7:
            n=5
        packets=[]
        for _ in range(n):
            frame=64 if (i==10 and p<7) or rng.randrange(100)<(35 if i in (5,6,9) else 7) else size
            hold=life*1000
            if j%3==1:
                hold=hold*rng.randint(1,19)//10
            if j%3==2 and hold:
                hold=((t+hold+1999999)//2000000)*2000000-t
            if rng.randrange(40)==0:
                hold+=rng.randint(10000,30000)*1000
            packets.append((frame,hold,rng.randrange(3)==0,rng.randrange(13)==0))
        batches.append((t,packets))
        interference.append((tx*300+1400, 17500 if i in (6,10,11) and p%3==0 else 0,
                             250000+rng.randrange(4000)))
        t+=period*1000+rng.randrange(40000)
    params=dict(horizon_ns=t,budget_pages=budget,bulk_limit=64 if budget>=320 else 16,
                order=0 if budget<320 else 3,reject_every=29 if budget<=224 else 0)
    return dict(seed=seed,family=family,partition="pilot" if pilot else
                "train" if i<7 else "validation" if i<10 else "test",
                pressure=profile,life_us=life,mode=j%3),batches,interference,params

def q(values,p):
    return sorted(values)[(len(values)*p-1)//100]

def run(case,v,cap,audit=False):
    info,events,bg,params=case
    r=simulate(events,"R2" if v=="R2T" else v,cap,persistent=v!="R2T",audit=audit,**params)
    c=r["counts"]
    assert r["drained"] and c["packets"]+c["drops"]==sum(len(b) for _,b in events)
    # Account for work through the last return even beyond the observation end.
    op={k:c[k]+r["after"][k] for k in c}
    result=dict(series=v,cap=cap,**op)
    for k in ("peak_pages","peak_bytes","peak_mapped","rest_bytes","rest_pages","rest_mapped",
              "rest_cache","rest_ptr","end_held","end_bytes","end_ring","max_deficit",
              "peak_refs","peak_frags","cache_peak","ptr_peak"):
        result[k]=r[k]
    result.update(little=r["little"],inflight_area=r["little"]["area_ns"],tail_area=r["little"]["tail_ns"],
                  init_maps=r["init"]["map"],close_unmaps=r["cleanup"]["unmap"])
    failures=[]
    if op["failures"] or op["drops"] or op["map_errors"] or r["end_ring"]!=128:
        failures.append("service")
    for mode in COSTS:
        polls=[cost(d,v,mode)+tx+irq for d,(tx,irq,_) in zip(r["polls"],bg,strict=True)]
        latency=[]
        finish=0
        for (t,packets),elapsed,(_,_,wait) in zip(events,polls,bg,strict=True):
            finish=max(t,finish)+elapsed
            latency.extend([finish-t+wait]*len(packets))
        total=cost(op,v,mode)+sum(tx+irq for tx,irq,_ in bg)
        result[mode]=dict(cpu=total,p95=q(polls,95),p99=q(polls,99),maximum=max(polls),
                          rx=q(latency,99),startup=cost(r["init"],v,mode),
                          close=cost(r["cleanup"],v,mode),late=cost(r["after"],v,mode),
                          poll_cpu=sum(polls)-sum(b[1] for b in bg),finish=finish)
        if finish>params["horizon_ns"] or total-result[mode]["late"]>params["horizon_ns"]:
            result[mode]["overload"]=True
    result["errors"]=failures
    return result

def qualify(x,ref,scale):
    errors=list(x["errors"])
    if x["packets"]!=ref["packets"] or x["bytes"]!=ref["bytes"]:
        errors.append("work")
    for k,lim in (("peak_bytes",512),("rest_bytes",384)):
        if x[k]>ref[k]+lim*1024:
            errors.append(k)
    for k in ("p95","p99","maximum","rx"):
        if 10*x[scale][k]>max(11*ref[scale][k],10*(ref[scale][k]+10000)):
            errors.append(k)
    if x[scale].get("overload"):
        errors.append("time")
    return errors

def enc(r):
    return json.dumps(r,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
def digest(b):
    return hashlib.sha256(b).hexdigest()

def episode(case,configs=CONFIGS,audit=False):
    info,events,bg,params=case
    arms=[]
    for v,n in configs:
        item=run(case,v,n,audit)
        base=arms[0] if arms else item
        item["exclude"]={k:qualify(item,base,k) for k in COSTS}
        arms.append(item)
    return dict(schema="mem01-v1",origin="synthetic",calibration="pre-MEM-T0",
                parent=digest(enc([events,bg])),**info,params=params,arms=arms)

def identity():
    files=[HERE/f for f in ("campaign.py","PROTOCOL.md","model/pages.py","model/__init__.py")]
    return {str(p.relative_to(HERE)):digest(p.read_bytes()) for p in files}

def shard(job):
    dest,i,pilot=job
    target=dest/(("pilot" if pilot else FAMILIES[i])+".jsonl")
    manifest=target.with_suffix(".json")
    if manifest.exists():
        m=json.loads(manifest.read_bytes())
        if m["code"]!=identity() or m["sha256"]!=digest(target.read_bytes()):
            raise ValueError("untrusted checkpoint")
        return m
    if disk_usage(dest).free < 4*1024**3+128*1024**2:
        raise OSError("disk reserve")
    temp=target.with_suffix(".partial")
    with temp.open("wb") as stream:
        for j in range(5 if pilot else 30):
            c=trace(j if pilot else i,j,pilot)
            stream.write(enc(episode(c,audit=pilot and j==0))+b"\n")
    temp.replace(target)
    result=dict(code=identity(),sha256=digest(target.read_bytes()),name=target.name,
                episodes=5 if pilot else 30,arms=len(CONFIGS))
    tmp=manifest.with_suffix(".pending")
    tmp.write_bytes(enc(result)+b"\n")
    tmp.replace(manifest)
    return result

def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("stage",choices=["pilot","dev","test"])
    cli.add_argument("dest",type=Path)
    cli.add_argument("--jobs",type=int,choices=(1,2,3,4),default=3)
    a=cli.parse_args()
    a.dest.mkdir(parents=True,exist_ok=True)
    if a.stage=="test":
        gate=HERE/"results/gate.json"
        if digest((a.dest/"gate.json").read_bytes())!=digest(gate.read_bytes()):
            raise ValueError("gate mismatch")
        if json.loads(gate.read_bytes())["code"]!=identity():
            raise ValueError("different experiment")
    indices={"pilot":[0],"dev":range(10),"test":range(10,12)}[a.stage]
    with ProcessPoolExecutor(max_workers=a.jobs) as executor:
        for result in executor.map(shard,[(a.dest,i,a.stage=="pilot") for i in indices]):
            print(result["name"],result["episodes"],result["sha256"],flush=True)

if __name__=="__main__":
    main()
