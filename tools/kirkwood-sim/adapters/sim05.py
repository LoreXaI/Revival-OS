"""Translate SIM-05 runs to dataset v1 tables plus the versioned poll side table."""
from collections import Counter
from dataclasses import asdict

from adapters.simulation import FRAME_BYTES, histogram, measure
from core.lab import Machine, percentile
from core.timed import Timed
from dataset.rules import digest
from profiles.workloads import SEEDS

# Exploratory cost of moving and serving an NFS byte on the core.
NFS_NS_BYTE=6
HOSTS=[dict(controller_id="pcie_7042",path="PCIe INTx",bound=True,ports=4,orion=9,
            irq=None,mapping=None,ncq=31,sata_count=0,sata_usec=0,
            missing_reason={"irq":"logical vector only","mapping":"bay not inferred"}),
       dict(controller_id="soc_kirkwood",path="SoC",bound=False,ports=2,orion=21,
            irq=None,mapping=None,ncq=None,sata_count=None,sata_usec=None,
            missing_reason={k:"unbound" for k in ("irq","mapping","ncq","sata_count","sata_usec")})]


def replay(case,stage,trace=False):
    params=dict(profile=case.profile,trace=trace,cpu_first=case.cpu_first,rx_usec=case.rx_usec)
    if case.engine=="atomic":
        machine=Machine(stage,**params)
    else:
        machine=Timed(stage,mask_pct=case.mask_pct,mmio=case.mmio,tail=case.tail,
                      probe=case.probe,**params)
    if case.app.startswith("nfs") and case.profile!="zero":
        machine.cost["software"]=NFS_NS_BYTE*(1<<23)
    return machine.run(case.events,case.horizon)


def local_rows(machine,stage):
    for i,slot in enumerate(machine.decisions):
        did=f"d{i}"
        decision=dict(decision_id=did,time_ns=slot["time_ns"],observable_state=slot["state"],
                      selected_action="r4" if stage=="r4" else 64,
                      available_actions=["r4"] if stage=="r4" else [16,32,48,64],
                      policy_id=stage,outcome_window_id="w0")
        complete=slot["end_ns"] is not None
        row=dict(decision_id=did,cpu_ns=slot["cpu_ns"],censored=not complete)
        if complete:
            delta=slot["delta"]
            row.update(useful_bytes=delta["tx"]*FRAME_BYTES, integrity=not delta["map_errors"],
                       progress=bool(delta["tx"] or delta["rx"] or delta["refill"] or delta["completed"]),
                       delay_histogram={"callback":histogram([slot["end_ns"]-slot["time_ns"]])})
        yield decision,row


def timing(machine,rid):
    for i,d in enumerate(machine.decisions):
        delta=d["delta"]
        end,write=d["end_ns"],d["write_ns"]
        main=d["main_ns"]
        yield dict(run_id=rid,decision_id=f"d{i}",entry_ns=d["time_ns"],exit_ns=end,
                   main_ns=main,ext_ns=d["ext_ns"],complete_request_ns=d["request_ns"],
                   complete_result=d["result"],rearm_ns=write,irq_overlap_ns=d["irq_ns"],
                   cpu_ns=d["cpu_ns"],last_main_to_write_ns=write-main[-1] if main and write is not None else None,
                   no_write=None if write is not None else ("censored" if end is None else "repoll"),
                   work=None if end is None else {k:delta[k] for k in ("tx","rx","attempts","refill")})


def record(c,case,stage):
    m=replay(case,stage)
    demand=Counter()
    for _,kind,n in case.events:
        demand[kind]+=n if kind in ("rx","tx","app") else 1
    family="burst-busy" if case.workload=="burst" else "timed-"+case.workload
    scenario=dict(family_id=family,workload=case.workload,seed=case.seed,trace_hash=digest(case.events),
                  duration_ns=case.horizon,warmup_ns=0,arrival_model="open-loop-v1.1",
                  offered_load=dict(demand),hardware_revision="88F6282 + 7042 model",
                  topology=dict(cores=1,mac_queues=1,controllers=HOSTS))
    cfg=dict(driver_stage=stage,tx_credit=None if stage=="r4" else 64,rx_budget=64,
             refill_credit=64 if stage=="c2" else None,rx_usec=case.rx_usec,tx_usec=0,
             sata_count=0,sata_usec=0,md_profile=case.storage,cesa_profile="disabled",
             instrumentation={"simulated_read_ns":case.probe})
    assumptions={k:v for k,v in asdict(case).items() if k not in ("seed","events","split")}
    assumptions.update(costs=digest(m.cost),tx_bytes=FRAME_BYTES)
    run=dict(source_kind="simulated",coverage_ns=m.clock.now,replica=SEEDS.index(case.seed%100),
             split=case.split,calibration_id="exploratory-1.1",status=m.status,assumptions=assumptions)
    if m.status!="success":
        reasons={"timeout":"horizon","error":"capacity exceeded or mapping error",
                 "precondition_failed":"administrative overlap","no_progress":"stalled poll or event limit"}
        run.update(stop_reason=reasons[m.status],failure_origin="model")
    window,outcome=measure(m)
    raw=window["raw_deltas"]
    for key in ("mmio_reads","mmio_writes","irq_sata","sata_done","offered_sata","pending_sata",
                "admitted_sata","dropped_sata","rejected_sata","admin_offered","admin_done"):
        raw["pcie_7042_"+key]=raw.pop(key,0)
    for port in (0,1):
        raw[f"pcie_7042_port{port}_retired"]=m.sata.ports[port].completions
    waits=[end-ready-used for name,ready,end,used in m.clock.jobs if name=="producer"]
    if waits:
        window["sample_counts"]["app_wait"]=len(waits)
        window["metrics"]["app_wait_p95_ns"]=percentile(waits)
    if case.engine=="timed":
        samples=[d["write_ns"]-d["time_ns"] for d in m.decisions if d["write_ns"] is not None]
        if samples:
            window["sample_counts"]["rearm"]=len(samples)
            window["metrics"]["rearm_p95_ns"]=percentile(samples)
    decisions,local=[],[]
    for decision,row in local_rows(m,stage):
        decisions.append(decision)
        local.append(row)
    rid=c.add(scenario,cfg,run,[window],[outcome,*local],decisions)
    row=dict(workload=case.workload,phase_ns=case.phase_ns,seed=case.seed,engine=case.engine,
             profile=case.profile,stage=stage,mask_pct=case.mask_pct,mmio_ns=case.mmio,
             tail_ns=case.tail,probe_ns=case.probe,cpu_first=int(case.cpu_first),status=m.status,
             polls=m.stats["polls"],irq_eth=m.stats["irq_eth"],irq_7042=m.stats["irq_sata"],
             drops=m.stats["drops"],pending_rx=m.stats["pending_rx"],
             app_wait_ns=waits[0] if case.workload=="shift" else None,
             **{k:window["metrics"].get(k) for k in ("cpu_ns","irq_off_ns","rx_p95_ns","app_wait_p95_ns",
                                                     "sata_p95_ns","rearm_p95_ns","fairness")},
             run_id=rid)
    return row, list(timing(m,rid)) if case.engine=="timed" else []
