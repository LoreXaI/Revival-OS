# SPDX-License-Identifier: GPL-3.0-or-later
"""Replay s12-derived scales as scenarios, not measured packet timings."""
import argparse
from collections import Counter
from hashlib import sha256
from itertools import product
from pathlib import Path

from core.clock import Slice
from core.lab import percentile
from dataset.k5 import tsv
from dataset.rules import check, decode, digest, encode
from k6.sim06.ethernet import PHASES, POSITIONS, STAGES, TimedMain

S12 = "389ded37b221669903200be7f369efce8482325c"
SIM06 = "19cd810b9889dd8fa4da3cf3ac3046dc98fced6c"
READ = 120*1024
COUNT = 12
TAIL = 2_000_000
WIRE = (READ+80)*8
ARMS = ("software","hardware")
ANCHORS = ("locked","software","midpoint","hardware")


class Producer(TimedMain):
    """Use one preemptible synthetic service per READ, replacing K5's app cost."""
    def external(self,kind,value):
        if kind != "app":
            return super().external(kind,value)
        ready = self.clock.now
        self.stats["offered_app"] += 1
        def done():
            self.delays["app"].append(self.clock.now-ready)
            self.stats["app_done"] += 1
            self.stats["app_bytes"] += READ
        self.clock.submit("producer","task",lambda: Slice(value,0,done))


def scales(data):
    check(data["source_kind"]=="physical" and data["provenance"]==S12, "wrong study")
    check(len(data["pairs"])==3, "missing pair")
    result = {}
    seen = set()
    for pair in data["pairs"]:
        key = pair["pair_id"]
        check(key not in result, "duplicate pair")
        result[key] = {}
        for arm in ARMS:
            row = pair[arm]
            ident = row["run_id"]
            check(ident.startswith("r12-") and ident not in seen, "wrong or duplicate run")
            seen.add(ident)
            size = row["smb_bytes"]
            check(size==48*1024**2 and row["duration_ns"]==60*10**9, "unmatched work")
            def norm(k):
                x = row[k]
                check(type(x) is int and 0<x<=row["duration_ns"], "invalid scale")
                return (x*READ+size//2)//size
            result[key][arm] = dict(run_id=ident,cpu_ns=norm("worker_cpu_ns"),
                                     active_ns=norm("active_get_ns"),full_ns=norm("duration_ns"))
    return result


def offer(scale,cadence,cost,group,anchor,phase):
    period = scale[cadence]["active_ns"]
    service = scale[cost]["cpu_ns"]
    check(service < period and group in (1,3) and anchor in ANCHORS, "unsupported scenario")
    center = sum(scale[k]["cpu_ns"] for k in ARMS)//2
    reference = scale[anchor]["cpu_ns"] if anchor in ARMS else center
    rows = []
    for i in range(COUNT):
        batch,slot = divmod(i,group)
        ready = batch*group*period
        tx = ready+(slot+1)*service+TAIL
        rx = (tx if anchor=="locked" else i*period+reference+TAIL)-phase
        rows.extend([(ready,"app",service),(tx,"tx",63),(rx,"rx",40)])
    return sorted(rows), (COUNT+1)*period


def replay(stage,events,horizon,main):
    m = Producer(stage,profile="high",main_pct=main).run(events,horizon)
    stats = m.stats
    tx = [t for t,k,_ in events if k=="tx"]
    jobs = [(start,end,cpu) for key,start,end,cpu in m.clock.jobs if key=="producer"]
    spare = [t-end-WIRE for t,(_,end,_) in zip(tx,jobs)]
    status = m.status
    if status=="success":
        check(len(jobs)==len(tx)==COUNT and stats["app_bytes"]==READ*COUNT, "read count")
        check(stats["rx_processed"]==COUNT*40 and stats["tx_descriptors"]==COUNT*63,
              "unequal MAC work")
        check(stats["cpu_task_ns"]==sum(cpu for _,_,cpu in jobs),"producer charge")
        if min(spare)<0:
            status = "impossible_release"
    eth = stats["cpu_irq_ns"]+stats["cpu_napi_ns"]
    check(eth+stats["cpu_task_ns"]+stats["cpu_idle_ns"]==m.clock.now,"time balance")
    waits = [end-start-cpu for start,end,cpu in jobs]
    return dict(status=status,ethernet_ns=eth,producer_ns=stats["cpu_task_ns"],
                total_cpu_ns=m.clock.now-stats["cpu_idle_ns"],irq_ns=stats["cpu_irq_ns"],
                irq_eth=stats["irq_eth"],polls=stats["polls"],rx=stats["rx_processed"],
                tx=stats["tx_descriptors"],drops=stats["drops"],bytes=stats["app_bytes"],
                wait_p95_ns=percentile(waits),tx_p95_ns=percentile(m.delays["tx"]),
                rx_p95_ns=percentile(m.delays["rx"]),min_spare_ns=min(spare,default=None))


def compare(events,horizon,main):
    arms = {k:replay(k,events,horizon,main) for k in STAGES}
    valid = all(x["status"]=="success" for x in arms.values())
    delta = arms["c2"]["ethernet_ns"]-arms["c1"]["ethernet_ns"] if valid else None
    best = None
    if valid:
        floor = min(r["ethernet_ns"] for r in arms.values())
        best = "+".join(k for k in STAGES if arms[k]["ethernet_ns"]==floor)
    return dict(trace_sha256=digest(events),horizon_ns=horizon,valid=valid,
                c2_minus_c1_ns=delta,best=best,**{f"{k}_{n}":v for k in arms
                                                for n,v in arms[k].items()})


def sweep(config):
    for (pair,scale),cadence,group,anchor,phase,main in product(
            config.items(), ARMS, (1,3), ANCHORS, PHASES, POSITIONS):
        both = {}
        for cost in ARMS:
            events,horizon = offer(scale,cadence,cost,group,anchor,phase)
            both[cost] = compare(events,horizon,main)
        a,b = (both[k] for k in ARMS)
        changed = a["best"]!=b["best"] if a["valid"] and b["valid"] else None
        for cost,metrics in both.items():
            yield dict(source_kind="simulated",pair_id=pair,cadence=cadence,cost=cost,
                       group=group,rx_anchor=anchor,phase_ns=phase,main_pct=main,
                       winner_changes_with_cost=changed,**metrics)


def generate(src,dest):
    data = src.read_bytes()
    config = scales(decode(data.decode()))
    dest.mkdir(parents=True,exist_ok=False)
    rows = list(sweep(config))
    raw = tsv(rows)
    (dest/"triples.tsv").write_bytes(raw)
    changes = {a:Counter(str(r["winner_changes_with_cost"]) for r in rows
                        if r["rx_anchor"]==a and r["cost"]=="software") for a in ANCHORS}
    manifest = dict(schema="producer-sensitivity-v1",source_kind="simulated",fit_allowed=False,
                    revision=S12,input_sha256=sha256(data).hexdigest(),
                    sim06_revision=SIM06,script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                    scales=config,read_bytes=READ,reads=COUNT,wire_ns=WIRE,tail_ns=TAIL,
                    triples=len(rows),invalid=sum(not r["valid"] for r in rows),
                    changes_by_anchor=changes,triples_sha256=sha256(raw).hexdigest())
    (dest/"manifest.json").write_text(encode(manifest)+"\n")
    return changes


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("source",type=Path)
    cli.add_argument("out",type=Path)
    args = cli.parse_args()
    print(encode(generate(args.source,args.out)))
