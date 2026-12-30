"""SCHED-00. Anonymous guest, physical controls and conditional SIM-08, kept separate."""
from bisect import bisect_right
from math import ceil, floor
import json
from pathlib import Path
from statistics import median

from raid1_opt02 import opt02
from sim08.governor import simulate
from sim08.release import carry, pacing
from .extract import INPUT
from .guest import cases
from .identity.verify import require, digest

HERE = Path(__file__).resolve().parent
RATES = (8,16,24,32,40,48,64)


def delta(x, y):
    return [b-a for a,b in zip(x,y,strict=True)]


def phase(row):
    cap, delay, sectors = row["cap"], row["phase"], row["sectors"]
    check = bool(cap)
    read = delay >= 0
    require(sectors==262016 and (check or read), "geometry")
    cpu,b,c = [delta(x,y) for x,y in zip(row["start"],row["stop"],strict=True)]
    ns,last,max_gap,active,polls = row["result"]
    edge=cpu.pop(0)
    require(0 < ns <= edge and len(cpu)==10 and min(cpu)>=0, "time")
    require(min(b[2],c[2])>=check*sectors and
            b[2]+c[2]==2*check*sectors+16384*read, "sectors")
    require(all(dev[8]==0 for k in ("start","stop") for dev in row[k][1:]),"outstanding")
    ticks=sum(cpu[:8])-sum(cpu[3:5])
    dose=sectors/2048 if check else 0
    result=dict(cap_KiB_s=cap, arrival_ms=delay, joint_ms=ns/1e6,
                raid_MiB_s=dose*1e9/ns, ticks=ticks, busy_pct=ticks*1e9/edge,
                all_busy_ms_per_raid_MiB=10*ticks/dose if dose else None,
                member_reads=b[0]+c[0], merged=b[1]+c[1], polls=polls)
    if read:
        gaps=row["reader"]
        begin,end,first,final=row["span"]
        require(len(gaps)==64 and min(gaps)>0 and max(gaps)==max_gap and
                0<=begin<=last-sum(gaps)<last<=end<=ns and
                active==64*check,"reader coverage")
        base,total=[sum(dev[2] for dev in row[k][1:]) for k in ("start","stop")]
        require(base <= first and first+16384<=final<=total,"reader members")
        result["reader"]=dict(active=active, begin_ms=begin/1e6, end_ms=end/1e6,
                              MiB_s=8e9/sum(gaps),
                              p50_p95_p99_max_ms=[sorted(gaps)[ceil(p*64/100)-1]/1e6
                                                   for p in (50,95,99,100)],
                              mirror_equivalent_MiB=[(first-base)/4096,(final-first-16384)/4096,
                                                     (total-final)/4096])
    else:
        require(last==max_gap==active==0 and polls>0, "solo")
    return result


def guest(boots):
    require(len(boots)==4, "orders")
    measurements=[]
    for i,boot in enumerate(boots):
        src=boot["inputs"]
        require(src["boot"]["kernel"]=="c646275046a2d25ce0dc8ced7fd4b296bf4aec557ccf00db4633c2ddf12ff67e"
                and src["kit"]["raid1.ko"]=="6ec4adcdeb62b21182223669dc932e86866b778ee35932636e97f1283a3676b6"
                and src["boot"]==boots[0]["inputs"]["boot"], "identity")
        rows=boot["rows"]
        require([(x["cap"],x["phase"]) for x in rows]==cases(i), "sequence")
        measurements.append([phase(r) for r in rows])
    return measurements


def service(controls):
    require(len(controls)==2, "orders")
    out=[]
    for row in controls:
        d=row["deliveries_ns"]
        require(len(d)==7 and min(d)>0 and 0<=row["app_ns"]-sum(d)<1000000,"GET")
        out.append(dict(rate=49e9/row["app_ns"], worker_ms_MiB=10*row["worker_ticks"]/49,
                        max_ms=max(d)/1e6, retrans=row["retrans"]))
    return out


def pressure(capacity, cap, which, slots):
    """Reuse SIM-08 v2. Equivalent service already contains comparison, pool and I/O."""
    policy=carry.Carry() if which=="carry" else which
    events,waits,end=pacing.simulate(policy, capacity=capacity, cap=cap, depth=slots)
    done=[e[1] for e in events]
    require(len(done)==8191 and done[-1]==end,"full dose")
    # Phase sensitivity for a 100 ms service arriving on a 10 ms grid.
    sample=[(bisect_right(done,t+100000)-bisect_right(done,t))/16
            for t in range(1000000, end-100000,10000)]
    return dict(rate_MiB_s=len(done)/16*1e6/end,
                peak100_MiB=pacing.peak(events,100000,1)/1024,
                no_progress_fraction=sample.count(0)/len(sample),
                median100_MiB=median(sample), suspensions=len(waits),
                waits_per_s=len(waits)*1e6/end)


def retrospective(old, runs):
    """Fixed SIM-08 kernel model with earlier uncapped guest service as sole input."""
    speed=floor(median(old)*1024)/1024
    comparisons=[]
    for group in runs[:2]:
        free=next(x for x in group if x["cap_KiB_s"]==200000 and x["arrival_ms"]<0)
        for x in group:
            cap=x["cap_KiB_s"]
            if x["arrival_ms"]>=0 or cap==200000:
                continue
            model=simulate(cap=cap/1024,capacity=speed,depth=31,wheel=True,
                           array_sectors=262016)["summary"]
            observed=x["raid_MiB_s"]
            comparisons.append(dict(cap=cap, predicted=model["speed_MiB_s"], observed=observed,
                model_error_pct=100*(model["speed_MiB_s"]/observed-1),
                constant_cost_error_ticks=free["ticks"]-x["ticks"]))
    return dict(prior_guest_MiB_s=speed, cases=comparisons)


def report(data):
    require(data["pins"]==INPUT, "CTR provenance")
    ctr=service(data["ctr"])
    profiles=opt02.report(opt02.load())["physical"]
    u=profiles["LDMIA-U"]
    measured=u["total"]
    cost=measured["cpu_ms_MiB"]
    rates={}
    for rate in RATES:
        room=1000-rate*cost
        rates[str(rate)]=dict(
            cpu_pct=rate*cost/10,
            interval_extremes_pct=[v*rate/10 for v in u["interval_ranges"]["cpu_ms_MiB"]],
            sustained_worker_only_ceiling=[room/c["worker_ms_MiB"] for c in ctr],
            residual_points_at_control=[(room-c["worker_ms_MiB"]*c["rate"])/10 for c in ctr])
    capacity=floor(1024*measured["rate_MiB_s"])/1024
    sims={str(slots):{str(cap):{p:pressure(capacity,cap,p,slots)
                       for p in ("native","smooth","carry")}
                      for cap in (*RATES,None)} for slots in (4,31)}
    runs=guest(data["boots"])
    return dict(physical=dict(ctr=ctr, u02=measured,
                              worker_only_md_ceiling=[(1000-c["worker_ms_MiB"]*c["rate"])/cost for c in ctr]),
                guest=runs, retrospective=retrospective(data["old"],runs), constant_cost=rates, sim08=sims)


if __name__=="__main__":
    raw=(HERE/"samples.json").read_bytes()
    require(digest(raw)=="513f05d07947a4a8203231d97ed8968868c6c8b7a3f7625fe7fd0ee9548ddc33","samples")
    print(json.dumps(report(json.loads(raw)),indent=2,sort_keys=True,allow_nan=False))
