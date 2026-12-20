# SPDX-License-Identifier: GPL-3.0-or-later
"""Exogenous, paired workloads. No outcomes, optimization or engine imports."""
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
from random import Random

S12 = "389ded37b221669903200be7f369efce8482325c"
PRODUCTION_SHA = "8c2d1fe0d72ec76c0b4db1efd53095bd643608d9e86c708925cd3d4d0265a493"
SMB_CHUNK = 12*1024


@dataclass(frozen=True)
class Load:
    name: str
    family: str
    split: str
    cost: str
    period_ns: int
    phase_us: int
    # Ordered (TX descriptors, RX frames) per batch.
    batches: tuple
    holes: int = 0
    fault: int = None
    disks: tuple = ()
    fanout: int = 1
    arm: str = None


PLAN = (
    Load("light","intermittent","train","low",3_000_000,130,
         ((1,1),(4,2),(2,1))),
    Load("tx-sustained","tx","train","mid",1_200_000,90,
         ((64,4),(96,8),(112,6),(128,8),(120,5))),
    Load("tx-stairs","tx","train","high",1_300_000,320,
         ((8,5),(16,7),(24,9),(48,11),(96,13),(129,15))),
    Load("rx-sustained","rx","train","high",1_050_000,80,
         ((8,48),(10,64),(9,65),(12,96),(8,112))),
    Load("duplex","duplex","train","mid",1_000_000,255,
         ((32,48),(64,64),(80,81),(63,48))),
    Load("raid-check","storage","train","mid",1_100_000,250,
         ((48,12),(64,10),(48,14),(65,11)),disks=(0,35,350,380,700,745)),
    Load("sata-overlap","storage","train","high",950_000,400,
         ((63,40),(65,39),(63,42),(96,40)),disks=(250,251,399,401)),
    Load("refill-debt","memory","train","high",1_200_000,320,
         ((23,48),(63,79),(32,64),(80,80)),holes=64),
    Load("refill-oom","memory","train","mid",1_100_000,650,
         ((8,31),(48,64),(64,80),(32,48)),holes=20,fault=1),
    Load("nfs-capped","nfs","validation","mid",976_562,180,
         ((8,2),)*4),
    Load("nfs-free","nfs","validation","high",950_000,210,
         ((88,13),(96,16),(72,12),(104,14))),
    Load("dlna","stream","validation","low",4_000_000,310,
         ((24,3),(20,2),(24,3),(16,2))),
    Load("tx-burst","pulsed","validation","high",1_900_000,402,
         ((144,36),(9,6),(159,40),(8,4),(128,32))),
    Load("smb-software","encrypted","test","high",0,0,
         ((12,3),)*3,arm="software"),
    Load("smb-cesa","encrypted","test","high",0,0,
         ((12,3),)*3,arm="hardware"),
    Load("rtorrent","peers","test","high",1_500_000,175,
         ((96,48),(128,80),(88,56),(112,64)),fanout=8),
    Load("amule","peers","test","mid",1_400_000,340,
         ((48,96),(64,112),(32,80),(48,64)),fanout=16),
    Load("transition","switch","test","high",1_300_000,400,
         ((2,1),(3,2),(128,4),(124,8),(8,96),(4,112))),
)


def production(path):
    raw = Path(path).read_bytes()
    if sha256(raw).hexdigest()!=PRODUCTION_SHA:
        raise ValueError("unverified s12 projection")
    data = json.loads(raw)
    if data["source_kind"]!="physical" or data["provenance"]!=S12:
        raise ValueError("s12 provenance")
    params = {}
    for arm in ("software","hardware"):
        rows = [p[arm] for p in data["pairs"]]
        if len(rows)!=3 or any(r["smb_bytes"]!=48*1024**2 or not r["run_id"].startswith("r12-")
                               for r in rows):
            raise ValueError("matched s12 arms")
        def per_chunk(k):
            # The median is taken over all three verified pairs for each parameter.
            middle = sorted(r[k] for r in rows)[1]
            return (middle*SMB_CHUNK+rows[0]["smb_bytes"]//2)//rows[0]["smb_bytes"]
        params[arm] = (per_chunk("active_get_ns"),per_chunk("worker_cpu_ns"))
    return params


def trace(spec,period,service,seed):
    rng = Random(seed)
    stream = []
    for i,(tx,rx) in enumerate(spec.batches):
        start = i*period+rng.randrange(4000)
        if spec.arm:
            stream.append((start,"app",SMB_CHUNK))
            phase = service+200_000
        else:
            phase = spec.phase_us*1000
        # Each synthetic peer contributes one RX microbatch and one TX microbatch.
        for _ in range(spec.fanout):
            jitter = rng.randrange(120_000) if spec.fanout>1 else 0
            stream.append((start+jitter,"rx",rx//spec.fanout))
            stream.append((start+jitter+phase+rng.randrange(3000),"tx",tx//spec.fanout))
        for index,offset in enumerate(spec.disks):
            stream.append((start+offset*1000,"sata",index%2))
    return sorted(stream)


def build(spec,index,params):
    period,service = params[spec.arm] if spec.arm else (spec.period_ns,None)
    horizon = len(spec.batches)*period
    if spec.name=="nfs-capped":
        horizon = 3_906_250
    seeds = (7201+2*index,7202+2*index)
    prefix,events = [trace(spec,period,service,seed) for seed in seeds]
    if prefix==events or not 0<horizon<=20_000_000:
        raise ValueError("profiling trace reused or invalid horizon")
    tx_bytes = sum(tx for tx,_ in spec.batches)*1024
    rx_bytes = sum(rx for _,rx in spec.batches)*1024
    for series in (prefix,events):
        for kind,n in (("tx",tx_bytes),("rx",rx_bytes)):
            if sum(v for _,k,v in series if k==kind)*1024 != n:
                raise ValueError("fragmentation mismatch")
        if any(t<0 or t>=horizon for t,_,_ in series):
            raise ValueError("demand outside window")
    return dict(name=spec.name,family=spec.family,split=spec.split,events=events,prefix=prefix,
                horizon_ns=horizon,cost=spec.cost,holes=spec.holes,fault=spec.fault,
                tx_bytes=tx_bytes,rx_bytes=rx_bytes,app_ns=service,
                seeds=list(seeds),period_ns=period,source_kind="simulated")


def scenarios(production_path):
    params = production(production_path)
    rows = [build(spec,i,params) for i,spec in enumerate(PLAN)]
    owners = {}
    traces = set()
    for row in rows:
        if owners.setdefault(row["family"],row["split"])!=row["split"]:
            raise ValueError("split contamination")
        for key in ("events","prefix"):
            signature = tuple(row[key])
            if signature in traces:
                raise ValueError("duplicate event sequence")
            traces.add(signature)
    return rows
