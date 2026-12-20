"""Equal-work measurements. End-of-callback timestamps include any IRQ preemption."""
from collections import deque
from .engine import Experiment,BASE
from core.timed import Timed
from core.lab import percentile

MIB=1<<20
SERVICES=("tx","rx","refill","sata","app")


def observe(m,horizon):
    slots=m.decisions
    if not slots or m.status!="success" or any(s["delta"] is None for s in slots):
        return None
    d=[s["delta"] for s in slots]
    tx,rx=(sum(r[k] for r in d) for k in ("tx","rx"))
    gaps=[b["time_ns"]-a["time_ns"] for a,b in zip(slots,slots[1:])]
    return dict(tx_rate=tx*10**9//horizon,rx_rate=rx*10**9//horizon,
                tx_fraction=1000*tx//max(1,tx+rx),irq_rate=m.stats["irq_eth"]*10**9//horizon,
                poll_rate=len(d)*10**9//horizon,holes=max(s["state"]["holes"] for s in slots),
                oom=sum(r["alloc_errors"] for r in d),jitter_us=(max(gaps)-min(gaps))//1000 if gaps else 0,
                **{k+"_limit_permille":1000*sum(r[k]==64 for r in d)//len(d)
                   for k in ("tx","rx","attempts")})


def execute(case,credits=BASE,*,stage="c2",selector=None,prefix=False,mask=50):
    options=dict(mask_pct=mask,holes=case["holes"],profile=case["cost"])
    m=Experiment(credits,selector,**options) if stage=="c2" else Timed(stage,**options)
    if case.get("app_ns") is not None:
        m.cost["software"]=round(case["app_ns"]*8*MIB/12288)
    if case["fault"]:
        m.first_fault={"fail_at":case["fault"]}
    events=case["prefix"] if prefix else case["events"]
    horizon=case["horizon_ns"]
    m.run(events,horizon)
    if prefix:
        return observe(m,horizon)
    s=m.stats
    drops=s["drops"]
    active=m.clock.now-s["cpu_idle_ns"]
    if active!=sum(s["cpu_"+k+"_ns"] for k in ("napi","irq","task","deferred")):
        raise RuntimeError("single-core conservation")
    demand={k:s["offered_"+k] for k in m.delays}
    demand["refill"]=case["holes"]+demand["rx"]
    delays=dict(m.delays,refill=[])
    queue=deque([0]*case["holes"])
    spans=[]
    for slot in m.decisions:
        d=slot["delta"]
        if not d:
            continue
        end=slot["end_ns"]
        spans.append(end-slot["time_ns"])
        queue.extend([end]*d["rx"])
        delays["refill"].extend(end-queue.popleft() for _ in range(d["refill"]))
    unmet={k:demand[k]-len(delays[k]) for k in SERVICES}
    if min(unmet.values())<0:
        raise RuntimeError("over-service")
    fractions=[len(delays[k])/demand[k] for k in ("tx","rx","refill") if demand[k]]
    reasons=[]
    if m.status!="success":
        reasons.append(m.status)
    if drops or s["map_errors"]:
        reasons.append("integrity")
    if any(unmet.values()) or m.mac.holes or queue:
        reasons.append("incomplete")
    if m.orion.raw or m.orion.visible or m.mac.scheduled or m.mac.timer or m.orion.posted:
        reasons.append("pending_irq")
    size=case["tx_bytes"]+case["rx_bytes"]
    if not size:
        raise ValueError("no offered payload")
    charge=None if reasons else size/MIB
    metrics=dict(cpu_ns=active,available_ns=horizon-active+s["cpu_task_ns"],
                 cpu_ms_MiB=active/1e6/charge if charge else None,
                 irq_MiB=s["irq_eth"]/charge if charge else None,polls_MiB=s["polls"]/charge if charge else None,
                 offered_bytes=size,throughput_MiB_s=charge*1e9/horizon if charge else None,
                 max_poll_ns=max(spans,default=None),polls=s["polls"],irq=s["irq_eth"],
                 drops=drops,alloc_errors=s["alloc_errors"],oom_end=m.mac.oom,
                 fairness=sum(fractions)**2/(len(fractions)*sum(x*x for x in fractions))
                    if any(fractions) else None,unmet=unmet,status=m.status,reasons=reasons)
    for k in SERVICES:
        for p in (95,99):
            metrics[f"{k}_p{p}_ns"]=percentile(delays[k],p)
    if selector:
        metrics["decisions"]={k:getattr(selector,k) for k in ("observed","checks","changes","fallbacks")}
    return metrics


def qualify(row,baseline):
    if baseline["reasons"]:
        row["reasons"].append("invalid_reference")
    if not row["reasons"]:
        fields=["max_poll_ns"]+[f"{s}_p{p}_ns" for s in SERVICES for p in (95,99)]
        for field in fields:
            orig=baseline[field]
            if orig is not None and (row[field] is None or 5*row[field]>max(6*orig,5*(orig+10000))):
                row["reasons"].append("late_"+field)
    return row
