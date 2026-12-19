"""Project open-loop replays into a campaign. No physical performance predictions."""
from collections import Counter
from itertools import product

from core.lab import Machine, percentile
from dataset.rules import digest
from profiles.workloads import arrivals, seed_for, shifted, FAMILIES, SEEDS, COSTS, HORIZON, CREDITS, STAGES

FRAME_BYTES = 1448
NEGATIVES = {
    "guard": ([(0, "tx", 48), (15000, "guard", 1)], 50000),
    "ext": ([(1000, "ext", 1)], 50000),
    "timer": ([(0, "rx", 1)], 250000),
    "full": ([(0, "sata", 0)] * 32, 500000),
}


def histogram(delays):
    # Lower edge of each power-of-two bucket in ns. Zero has its own bin.
    return dict(Counter(str(1 << (x.bit_length()-1) if x else 0) for x in delays))


def measure(m):
    s = m.stats
    raw = dict(s)
    for name in ("tx_descriptors rx_processed polls refill_attempts refill_success "
                 "complete_requests completions rearms map_errors alloc_errors irq_eth irq_sata "
                 "irq_none irq_entries offered_tx offered_rx offered_app offered_sata sata_done "
                 "app_done app_bytes").split():
        raw[name] = s[name]
    for kind in ("tx","rx"):
        raw["waiting_timer_"+kind] = len(m.timers[kind])
        raw["mac_"+kind+"_frames"] = s["admitted_"+kind] - len(m.timers[kind])
    raw["tx_skbs"] = raw["mac_tx_frames"]
    raw["guard_stops"] = int(m.status=="guard_stop")
    span = m.clock.now
    useful = s["tx_descriptors"] * FRAME_BYTES
    cpu = span - s["cpu_idle_ns"]
    metrics = dict(cpu_ns=cpu, irq_off_ns=s["irq_off_ns"])
    missing, den = {}, {}
    if useful:
        den["useful_bytes"] = useful
        metrics.update(cpu_ms_MiB=cpu/1e6*1048576/useful, throughput_Bps=useful*10**9/span)
    else:
        missing.update(cpu_ms_MiB="no TX completed", throughput_Bps="no TX completed")
    samples, fractions = {}, []
    for key, values in m.delays.items():
        samples[key] = len(values)
        if s["offered_"+key]:
            fractions.append(len(values)/s["offered_"+key])
        if values:
            for p in (95,99):
                metrics[f"{key}_p{p}_ns"] = percentile(values,p)
    if sum(fractions):
        metrics["fairness"] = sum(fractions)**2 / (len(fractions)*sum(x*x for x in fractions))
    else:
        missing["fairness"] = "no completed traffic"
    if samples["rx"]:
        metrics["latency_ns"] = metrics["rx_p95_ns"]
    else:
        missing["latency_ns"] = "no RX completed"
    window = dict(window_id="w0", start_ns=0, end_ns=span, metrics=metrics, raw_deltas=raw,
                  denominators=den, sample_counts=samples, percentile_method="nearest_rank",
                  missing_reasons=missing, flags=["synthetic", "single_descriptor"])
    outcome = dict(useful_bytes=useful, cpu_ns=cpu, drops=s["drops"],
                   delay_histogram={k: histogram(v) for k,v in m.delays.items()},
                   integrity=not (s["map_errors"] or s["drops"]),
                   progress=m.status=="success", guard_events=raw["guard_stops"],
                   censored=m.status in ("timeout","no_progress","guard_stop"))
    return window, outcome


def record(campaign, family, mode, events, horizon, seed, split, profile, stage, credit,
           *, trace=False, cpu_first=False):
    m = Machine(stage, credit, profile=profile, trace=trace, cpu_first=cpu_first).run(events,horizon)
    demand = Counter()
    for _,kind,n in events:
        demand[kind] += n if kind in ("rx","tx","app") else 1
    scenario = dict(family_id=family, workload=mode, seed=seed, trace_hash=digest(events),
                    duration_ns=horizon, warmup_ns=0, arrival_model="open-loop-v1",
                    offered_load=dict(demand), hardware_revision="88F6282 + 7042 model",
                    topology=dict(cores=1, mac_queues=1, active_pcie_ports=2, soc_sata=False))
    config = dict(driver_stage=stage, tx_credit=None if stage=="r4" else credit,
                  rx_budget=64, refill_credit=64 if stage=="c2" else None,
                  rx_usec=250, tx_usec=0, sata_count=0, sata_usec=0, md_profile="disabled",
                  cesa_profile="disabled", instrumentation="simulated")
    run = dict(source_kind="simulated", coverage_ns=m.clock.now, replica=SEEDS.index(seed % 100),
               split=split, calibration_id="exploratory-v1", status=m.status,
               assumptions=dict(profile=profile, costs=digest(m.cost), tx_bytes=FRAME_BYTES,
                                cpu_first=cpu_first, projection="open-loop-v1"))
    if m.status != "success":
        reasons = {"error":"capacity exceeded", "no_progress":"persistent EXT",
                   "timeout":"pending at horizon", "guard_stop":"injected guard"}
        run.update(stop_reason=reasons[m.status], failure_origin="bench" if m.status=="guard_stop" else "model")
    window, outcome = measure(m)
    outcomes, decisions = [outcome], []
    for i, d in enumerate(m.decisions):
        did = f"d{i}"
        decisions.append(dict(decision_id=did, time_ns=d["time_ns"], observable_state=d["state"],
                              available_actions=["r4"] if stage=="r4" else [16,32,48,64],
                              selected_action="r4" if stage=="r4" else credit, policy_id=stage,
                              outcome_window_id="w0"))
        complete = d["end_ns"] is not None
        local = dict(decision_id=did, cpu_ns=d["cpu_ns"], censored=not complete)
        if complete:
            delta = d["delta"]
            local.update(useful_bytes=delta["tx"]*FRAME_BYTES, integrity=not delta["map_errors"],
                         progress=bool(delta["tx"] or delta["rx"] or delta["refill"] or delta["completed"]),
                         delay_histogram={"callback":histogram([d["end_ns"]-d["time_ns"]])})
        outcomes.append(local)
    rid = campaign.add(scenario, config, run, [window], outcomes, decisions)
    return rid, m


def simulate(campaign, *, small=False):
    traces = {}
    if not small:
        for (net,disk), split in FAMILIES.items():
            modes = ("eth","disk","both","all") if (net,disk)==("spaced","light") else ("all",)
            for mode, seed, profile in product(modes,SEEDS,COSTS):
                seed = seed_for(split, seed)
                events = arrivals(net,disk,seed,mode)
                for stage, credit in CREDITS if mode=="all" else STAGES:
                    record(campaign, f"{net}-{disk}", mode, events, HORIZON, seed, split,
                           profile, stage, credit)
    for stage,credit in CREDITS:
        record(campaign,"mixed","mixed",[(0,"rx",40),(250000,"tx",63)],500000,
               17,"train","mid",stage,credit)
    for name, (events,horizon) in NEGATIVES.items():
        record(campaign,"negative-"+name,name,events,horizon,17,"train","mid","r4",64)
    for offset in (0,2000,60000):
        for first in (False,True):
            rid,m = record(campaign,"shift","shift",shifted(offset),100000,
                           17,"train","mid","c2",64,trace=True,cpu_first=first)
            traces[rid] = (offset,first,m.clock.trace)
    return traces
