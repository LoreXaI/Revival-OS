# SPDX-License-Identifier: GPL-3.0-or-later
"""SYS-01 paired sensitivities on SIM-05. No hardware GET or guest time input."""
from collections import Counter
from hashlib import sha256
from itertools import product
import argparse
import json
from statistics import median

from . import forecast, sweep
from core.clock import Clock, Slice

MS, SEC, START = sweep.MS, sweep.SECOND, sweep.WARM
MIB = 1 << 20
SIZES = (8,)*6+(1,)
COMMON = 4*SEC
FACTORS = ("direct", "reuse", "local_guard", "optimized_services")
ARMS = ["".join(x) for x in product("01", repeat=4)]
PHASES = sweep.DESIGN["health_phase_16ths"]
CONTEXT = dict(nfs=["solo", "cap8", "free"], dashboard=[False, True],
               disk=["spinning", "standby"], pressure=[False, True])
PRIMARY = tuple(v[0] for v in CONTEXT.values())
# Bundles of assumptions, not independent samples. Null = no transferred gain.
# Costs below are synthetic even when the event multiplicity is known.
PROFILES = {
    "null": dict(stack_ms=100, scale_pct=50, direct_pct=0, reuse_us=0,
                 health_pct=100, irq_pct=100, birth_us=0, dash_ms=25, nfs_ms=10,
                 pressure_ms=10, stall_ms=20, smart_ms=0),
    "central": dict(stack_ms=200, scale_pct=100, direct_pct=100, reuse_us=20,
                    health_pct=10, irq_pct=25, birth_us=1000, dash_ms=50, nfs_ms=20,
                    pressure_ms=30, stall_ms=50, smart_ms=20),
    "high": dict(stack_ms=300, scale_pct=150, direct_pct=100, reuse_us=80,
                 health_pct=10, irq_pct=25, birth_us=3000, dash_ms=100, nfs_ms=40,
                 pressure_ms=80, stall_ms=150, smart_ms=80)}
# Costs are per 8 MiB of SMB (stack, pressure, stall), per 1 MiB of NFS,
# per dashboard GET, per task birth, per avoided accept4+close, per health tick.
BIRTHS = dict(web=[36,30], cached=[15,12], checked=[31,22], supervisor=[69,69])
AVOIDED = {8:2*(69-1), 1:2*(9-1)}
METRICS = ("elapsed_ns", "rate_MiB_s", "busy_ns", "worker_ns", "guard_ns",
           "services_ns", "first_ns", "gap45_ns", "max_gap_ns", "busy_ns_per_MiB",
           "worker_ns_per_MiB", "nfs_MiB_s", "nfs_4s_MiB", "smb_4s_MiB", "slack10_ns")


def anchors():
    # Pair by original randomized triplet, then take the median saving. The
    # one small-message pair is a separate, especially uncertain endpoint.
    base = sweep.inputs()
    rows = sweep.checked("qk01/mem-v1/net.json", sweep.NET)["rows"]
    savings = {}
    for size, data in [(8, rows[9:]), (1, rows[6:9])]:
        blocks = [dict((r["variant"], r["cpu_ns"]) for r in data[i:i+3])
                  for i in range(0, len(data), 3)]
        savings[str(size)] = [b["stock"]-b["direct"] for b in blocks]
    return dict(**base, direct_pairs_ns=savings)


def plan(base):
    return dict(schema="sys01-combined-v1", fit_allowed=False, deployment_allowed=False,
                primary=dict(zip(CONTEXT, PRIMARY)), contexts=CONTEXT, arms=ARMS,
                bit_order=FACTORS, health_phase_16ths=PHASES, scenarios=PROFILES,
                windows=len(ARMS)*len(PHASES)*len(PROFILES)*24,
                input_pins=sweep.PLAN["inputs"], anchors=base,
                multiplicities=dict(sys01_guest_tasks=BIRTHS,
                                    host_replay_avoided_accept_close_per_READ=AVOIDED),
                assumptions=dict(worker_extra_ms_per_8MiB=80, tx_residual="stock wall - CPU",
                    uncertainty="conditional phase bands; bundled profiles, no probabilities",
                    cpu="SIM-05 task FIFO ns; four chunks per READ; no TCP feedback",
                    timing="health 4s in 8 parts, IRQ 1s, web sleep 2s, PIC 4.5s, supervisor sleep 15s",
                    ram="SMB and NFS RAM only; standby hypothetical; no MD or DRAM model",
                    concurrent="serialized 1 Gbit/s TX, 1 MiB NFS, 8 MiB/s cap or closed loop",
                    margins="49 MiB / 10 MiB/s minus elapsed, descriptive only",
                    limits="No SMART validity or safety claim. Physical use requires guard SHA and separate qualification."))


def trial(base, context, profile, phase, arm, *, reduce=None, trace=None, overlap=None):
    """Optional one-at-a-time reductions act before queueing and rounding.

    The default path must reproduce combined-v1 byte for byte. The link
    remains fixed. Trace separates CPU dispatch and SMB wait behind NFS.
    """
    def cost(name, ns):
        if reduce and name == reduce[0]:
            return ns - ns * reduce[1] // 100
        return ns

    if reduce is not None and (reduce[0] not in (
            "tx_cpu", "worker_extra", "stack_base", "pressure_cpu", "tx_residual",
            "pressure_wait", "health", "irq-watch", "web", "thermal", "supervisor",
            "storage", "dashboard", "nfs") or reduce[1] not in (5,10,20) or overlap):
        raise ValueError("outside sensitivity design")
    if overlap not in (None, "queue", "stack", "both"):
        raise ValueError("unknown overlap")
    if trace is not None:
        trace["link_wait_ns"] = 0
        trace["absorbed_ns"] = 0
    nfs, dash, disk, pressure = context
    if (arm not in ARMS or phase not in PHASES or
            any(x not in allowed for x, allowed in zip(context, CONTEXT.values(), strict=True))):
        raise ValueError("outside design")
    direct, reuse, local, opt = map(int, arm)
    p = PROFILES[profile]
    clock = Clock()
    delivered, nfs_done, late = [], [], []
    link = 0

    def cpu(owner, ns, after):
        clock.submit(owner, "task", lambda: Slice(cost(owner, ns), 0, after))

    def transmit(size, callback, *, smb=False):
        nonlocal link
        if trace is not None and smb:
            trace["link_wait_ns"] += max(0, link-clock.now)
        link = max(link, clock.now)+size*MIB*8
        clock.at(link, "TX", callback)

    def poll(name, first, period, ns, parts, limit):
        def start():
            origin = clock.now
            def part(i):
                def end():
                    if i+1 < parts:
                        clock.at(max(clock.now, origin+(i+1)*100*MS), name, lambda: part(i+1))
                    else:
                        if clock.now-origin > limit:
                            late.append(name)
                        clock.at(max(clock.now, origin+period), name, start)
                cpu(name, ns*(i+1)//parts-ns*i//parts, end)
            part(0)
        clock.at(first, name, start)

    h, i = (p["health_pct"],p["irq_pct"]) if local else (100,100)
    health = base["assumed_health_ns"]*p["scale_pct"]*h//10000
    irq = base["assumed_irq_ns"]*p["scale_pct"]*i//10000
    poll("health", phase*SEC//4, 4*SEC, health, 8, 9*SEC)
    poll("irq-watch", 500*MS, SEC, irq, 1, 3*SEC)
    if dash:
        poll("dashboard", START+150*MS, SEC, p["dash_ms"]*MS, 1, SEC)

    # Keep resident services separate from observer channels and dashboard
    # requests. Sleep from completion, not a constant rate of task savings.
    last_check = -10*SEC
    def periodic(name, first, delay):
        def start():
            nonlocal last_check
            family = name
            if name == "thermal":
                if clock.now//SEC-last_check//SEC >= 5:
                    last_check = clock.now
                    family = "checked"
                else:
                    family = "cached"
            cost = BIRTHS[family][opt]*p["birth_us"]*1000
            cpu(name, cost, lambda: clock.at(clock.now+delay, name, start))
        clock.at(first, name, start)

    periodic("web", 300*MS, 2*SEC)
    periodic("thermal", 700*MS, 4500*MS)
    periodic("supervisor", 11*SEC, 15*SEC)
    # Optional spinning-only periodic work. No changes to guard coverage.
    if disk == "spinning" and p["smart_ms"]:
        poll("storage", START+2500*MS, 30*SEC, p["smart_ms"]*MS, 1, 30*SEC)

    if nfs != "solo":
        def issue():
            def done():
                nfs_done.append(clock.now-START)
                earliest = START+len(nfs_done)*SEC//8 if nfs=="cap8" else clock.now
                clock.at(max(clock.now,earliest), "next-NFS", issue)
            cpu("nfs", p["nfs_ms"]*MS, lambda: transmit(1, done))
        clock.at(START, "first-NFS", issue)

    def read(index):
        size = SIZES[index]
        tx, wall = base[f"tx{size}"]
        gain = int(median(base["direct_pairs_ns"][str(size)]))
        worker = tx-direct*gain*p["direct_pct"]//100
        worker -= reuse*AVOIDED[size]*p["reuse_us"]*1000
        worker = cost("tx_cpu", worker) + cost("worker_extra", 80*MS*size//8)
        stack = cost("stack_base", p["stack_ms"]*MS*size//8)
        stack += cost("pressure_cpu", pressure*p["pressure_ms"]*MS*size//8)
        tx_delay = cost("tx_residual", wall-tx)
        delay = tx_delay
        delay += cost("pressure_wait", pressure*p["stall_ms"]*MS*size//8)
        if min(worker,stack,delay)<0:
            raise ValueError("negative service")
        def done():
            delivered.append(clock.now-START)
            if index == 6:
                clock.stopped = "delivered"
            else:
                read(index+1)
        def piece(j):
            ready = clock.now
            def quarter(x):
                return x*(j+1)//4-x*j//4
            def after():
                def resume():
                    if j == 3:
                        transmit(size, done, smb=True)
                    else:
                        piece(j+1)
                # Alternative sensitivity only. Count overlapping time once,
                # capped by this chunk's TX residual. Preserve service and
                # pressure wait. The original model keeps both serial.
                absorbed = 0
                if overlap:
                    queued = clock.now-ready-quarter(worker)-quarter(stack)
                    if queued < 0:
                        raise ValueError("overlap requires unscaled CPU owners")
                    if overlap in ("queue", "both"):
                        absorbed += queued
                    if overlap in ("stack", "both"):
                        absorbed += quarter(stack)
                    absorbed = min(absorbed, quarter(tx_delay))
                    if trace is not None:
                        trace["absorbed_ns"] += absorbed
                clock.at(clock.now+quarter(delay)-absorbed, "resume", resume)
            cpu("worker", quarter(worker), lambda: cpu("stack", quarter(stack), after))
        piece(0)

    clock.at(START, "first-SMB", lambda:read(0))
    clock.run(sweep.HORIZON)
    if clock.stopped!="delivered" or len(delivered)!=7 or (not overlap and delivered[-1]<COMMON):
        raise RuntimeError("uncovered horizon")
    # Task FIFO only, each service interval contiguous. Clip carry-in and
    # unfinished jobs; queue wait, TX and engine delay are NOT CPU service.
    used = Counter()
    for name,_,end,ns in clock.jobs:
        if end>START:
            used[name] += min(ns,end-START)
    if clock.current:
        used[clock.current.name] += min(clock.current.used, clock.now-START)
    if trace is not None:
        # All jobs have the same priority, no preemption. At most one
        # SMB stage can be ready at a time. Partition its waits by owner.
        waiting = Counter()
        previous = []
        for owner, ready, end, ns in clock.jobs:
            if owner in ("worker", "stack"):
                start = end-ns
                for other, left, right in reversed(previous):
                    if right <= ready:
                        break
                    waiting[other] += min(start, right) - max(left, ready)
                previous.clear()
            else:
                previous.append((owner, end-ns, end))
        trace["queue_by_owner"] = dict(waiting)
    elapsed = delivered[-1]
    busy = sum(used.values())
    if not 0 <= busy <= elapsed:
        raise RuntimeError("CPU balance")
    gaps = [b-a for a,b in zip(delivered, delivered[1:])]
    return dict(cpu_ns=dict(used), busy_ns=busy, idle_ns=elapsed-busy,
                elapsed_ns=elapsed, completions_ns=delivered, first_ns=delivered[0],
                gap45_ns=gaps[3], max_gap_ns=max(gaps), late_services=late,
                worker_ns=used["worker"], guard_ns=used["health"]+used["irq-watch"],
                services_ns=sum(used[k] for k in ("web","thermal","supervisor","storage")),
                busy_ns_per_MiB=round(busy/49), worker_ns_per_MiB=round(used["worker"]/49),
                rate_MiB_s=round(49*SEC/elapsed,8), slack10_ns=49*SEC//10-elapsed,
                nfs_MiB=len(nfs_done), nfs_MiB_s=round(len(nfs_done)*SEC/elapsed,8),
                nfs_4s_MiB=sum(t<=COMMON for t in nfs_done) if elapsed>=COMMON else None,
                smb_4s_MiB=sum(s for t,s in zip(delivered,SIZES) if t<=COMMON) if elapsed>=COMMON else None)


def summarize(rows):
    if set(rows)!=set(ARMS) or any(set(g)!=set(PHASES) for g in rows.values()):
        raise ValueError("unpaired design")

    def contrast(pairs):
        diff = Counter()
        changes = []
        for before, after in pairs:
            for phase in PHASES:
                a, b = rows[before][phase], rows[after][phase]
                changes.append(dict(speed_pct=100*(a["elapsed_ns"]/b["elapsed_ns"]-1),
                                    **{k:b[k]-a[k] for k in METRICS}))
                diff["faster"] += a["elapsed_ns"]>b["elapsed_ns"]
                diff["nfs4_less"] += a["nfs_4s_MiB"]>b["nfs_4s_MiB"]
                diff["longer_gap"] += a["max_gap_ns"]<b["max_gap_ns"]
        return dict(n=len(changes), **diff, delta={k:forecast.band(c[k] for c in changes)
                                                  for k in changes[0]})

    arms = {}
    for arm, phases in rows.items():
        values = list(phases.values())
        arms[arm] = dict(n=len(values), bands={k:forecast.band(x[k] for x in values) for k in METRICS},
            mad={k:forecast.mad([x[k] for x in values]) for k in METRICS},
            at_least_10=sum(x["slack10_ns"]>=0 for x in values),
            late=sum(bool(x["late_services"]) for x in values),
            versus_0000=contrast([("0000",arm)]))
    marginal = {}
    for j,key in enumerate(FACTORS):
        marginal[key] = contrast((a, a[:j]+"1"+a[j+1:]) for a in ARMS if a[j]=="0")
    return dict(arms=arms,marginal=marginal)


def report(base, raw=None):
    results = []
    digest = sha256()
    for context in product(*CONTEXT.values()):
        for scenario in PROFILES:
            label = dict(zip(CONTEXT,context), profile=scenario)
            rows = {}
            for arm in ARMS:
                rows[arm] = {}
                for phase in PHASES:
                    y = trial(base,context,scenario,phase,arm)
                    rows[arm][phase] = y
                    line = (sweep.emit(dict(label,arm=arm,phase=phase,result=y))+"\n").encode()
                    digest.update(line)
                    if raw is not None:
                        raw.write(line)
            results.append(dict(label, **summarize(rows)))
    return dict(plan=plan(base), grid_sha256=digest.hexdigest(),
                bands="p10,p50,p90 nearest rank; MAD around ordinary median across phases",
                contrast="after minus before by matched phase; speed_pct uses inverse elapsed ratio",
                results=results)


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--plan",action="store_true")
    mode.add_argument("--raw",type=argparse.FileType("xb"),help="new JSONL dump; summary to stdout")
    args = parser.parse_args()
    base = anchors()
    out = plan(base) if args.plan else report(base,args.raw)
    print(sweep.emit(out))
