# SPDX-License-Identifier: GPL-3.0-or-later
"""Three diagnostic observers on the SIM-05 core. No GET or QEMU time inputs."""
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
from statistics import median
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[3]))
from core.clock import Clock, Slice
from mem02 import netreport

ROOT = Path(__file__).resolve().parents[5]/"wiki/docs/testing/evidence"
NET = "7b38a4075ac4eaf1a316caa93b98c8cc82c70de5b75bb325c9034d38c5ae491f"
QUIET = "8b4e77d28056c9d0a1c06e527c947f673c2d3f1dc91253f2e180c0171cb2a456"
MS = 10**6
SECOND = 1000*MS
WARM = 8*SECOND
HORIZON = WARM+30*SECOND
ARMS = ("shell","local","relay")
DESIGN = dict(
    health_period_s=[2,4,8],  # IRQ always 1 s. 2 and 8 only for stress.
    health_phase_16ths=list(range(1,16,2)),
    observer_scale_pct=[50,100,150],
    background_ms_per_8MiB=[100,200,300],
    dashboard_ms_per_s=[0,50,100],
    delivery_batch=[1,2],
    pulse_parts=[1,8],
    arm=list(ARMS))
# Local and relay are hypotheses, not cost measurements.
FACTOR_PCT = {"shell":(100,100),"local":(10,25),"relay":(5,25)}
PLAN = dict(schema="eth06-observer-s1-study-v1",axes=DESIGN,
            assumed_pct_of_shell_health_irq=FACTOR_PCT, worker_extra_ms_per_8MiB=80,
            pulse_spacing_ms=100, irq_phase_ms=500, dashboard_phase_ms=150,
            physical_profile=dict(health_period_s=4,dashboard_ms_per_s=0),
            operational_qualification=False, fit_allowed=False,
            targets=["elapsed_ns","gap45_ns","busy_ns","worker_ns"],
            historical_check="all four endpoints on BOTH arms within 10 percent, "
              "absolute deltas within 20 percent or 100 ms, whichever larger",
            retrospective_pair="same inputs except phase, all ordered distinct phases",
            tolerances_are_diagnostic_only=True,
            projection="equal grid weights, p10/p50/p90 nearest rank; phase MAD within cell",
            inputs=dict(net=NET,quiet=QUIET))


def checked(name, pin):
    raw=(ROOT/name).read_bytes()
    if sha256(raw).hexdigest()!=pin:
        raise ValueError(name)
    return json.loads(raw)


def inputs():
    data=checked("qk01/mem-v1/net.json",NET)
    netreport.report(data)
    full=[r for r in data["rows"] if r["variant"]=="stock" and r["gather_B"]==8388688]
    small=[r for r in data["rows"] if r["variant"]=="stock" and r["gather_B"]==1048656]
    if (len(full),len(small))!=(6,1):
        raise ValueError("unexpected S1 sample")
    def tx(rows):
        return [int(median(x[k] for x in rows)) for k in ("cpu_ns","wall_ns")]
    quiet=checked("eth06/quiet-v1/quiet.json",QUIET)["quiet"]["separate"]
    # Two nominal health periods and eight IRQ periods. Credited ticks can
    # cross boundaries. This normalization is a scenario, not a per-call fit.
    return dict(tx8=tx(full),tx1=tx(small),
                assumed_health_ns=quiet["health"]["waited_ticks"]*10*MS//2,
                assumed_irq_ns=quiet["irq"]["waited_ticks"]*10*MS//8)


def trial(base, health_period_s, health_phase_16ths, observer_scale_pct,
          background_ms_per_8MiB, dashboard_ms_per_s, delivery_batch, pulse_parts, arm):
    clock=Clock()
    delivered=[]
    misses=[]
    def cpu(owner, ns, after):
        clock.submit(owner,"task",lambda: Slice(ns,0,after))

    def monitor(name, first, period, ns, parts, limit):
        def start():
            origin=clock.now
            def step(i):
                def end():
                    if i+1<parts:
                        clock.at(max(clock.now,origin+(i+1)*PLAN["pulse_spacing_ms"]*MS),
                                 name,lambda:step(i+1))
                    else:
                        if clock.now-origin>limit:
                            misses.append(name)
                        clock.at(max(clock.now,origin+period),name,start)
                cpu(name,ns*(i+1)//parts-ns*i//parts,end)
            step(0)
        clock.at(first,name,start)
    h,i=FACTOR_PCT[arm]
    period=health_period_s*SECOND
    monitor("health",(WARM+period*health_phase_16ths//16)%period,period,
            base["assumed_health_ns"]*observer_scale_pct*h//10000,pulse_parts,9*SECOND)
    monitor("irq-watch",PLAN["irq_phase_ms"]*MS,SECOND,
            base["assumed_irq_ns"]*observer_scale_pct*i//10000,1,3*SECOND)
    if dashboard_ms_per_s:
        monitor("dashboard",WARM+PLAN["dashboard_phase_ms"]*MS,SECOND,
                dashboard_ms_per_s*MS,1,HORIZON)
    # No host event timestamps are imported. Four equal pieces of work per
    # response allow a queued task to run between pieces on Clock's FIFO.
    def begin(index):
        size=1 if index==6 else 8
        tx,wall=base["tx"+str(size)]
        worker=tx+PLAN["worker_extra_ms_per_8MiB"]*MS*size//8
        background=background_ms_per_8MiB*MS*size//8
        delay=wall-tx
        def piece(j):
            def after():
                def next_step():
                    if j<3:
                        piece(j+1)
                    elif index<6 and (index+1)%delivery_batch:
                        begin(index+1)
                    else:
                        send()
                clock.at(clock.now+quarter(delay), "tx-resume",next_step)
            def quarter(x):
                return x*(j+1)//4-x*j//4
            cpu("worker",quarter(worker),lambda:cpu("stack",quarter(background),after))
        def send():
            def done():
                delivered.append(clock.now-WARM)
                if len(delivered)<=index:
                    send()
                elif index<6:
                    begin(index+1)
                else:
                    clock.stopped="delivered"
            # Serialization floor at 1 Gbit/s. Other work can use the core.
            clock.at(clock.now+(1 if len(delivered)==6 else 8)*8*1048576,"sink",done)
        piece(0)
    clock.at(WARM,"GET",lambda:begin(0))
    clock.run(HORIZON)
    if len(delivered)!=7 or clock.stopped!="delivered":
        raise RuntimeError("incomplete CPU sweep")
    # Completed and in-flight CPU service, clipped at both GET edges. All
    # slices have task priority, so no slice has run in disjoint intervals.
    used={}
    def charge(name,end,duration):
        used[name]=used.get(name,0)+min(duration,max(0,end-WARM))
    for name,_,end,duration in clock.jobs:
        charge(name,end,duration)
    if clock.current:
        charge(clock.current.name,clock.now,clock.current.used)
    elapsed=delivered[-1]
    if not 0<=sum(used.values())<=elapsed:
        raise RuntimeError("GET CPU balance")
    return dict(elapsed_ns=elapsed,gap45_ns=delivered[4]-delivered[3],
                busy_ns=sum(used.values()),worker_ns=used["worker"],
                guard_ns=used.get("health",0)+used.get("irq-watch",0),
                rate_MiB_s=round(49*SECOND/elapsed,6),late_services=sorted(set(misses)))


def rows():
    base=inputs()
    for values in product(*DESIGN.values()):
        case=dict(zip(DESIGN,values,strict=True))
        yield case,trial(base,**case)


def emit(x):
    return json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False)


if __name__=="__main__":
    if sys.argv[1:]==["--plan"]:
        print(json.dumps(dict(**PLAN,anchors=inputs()),indent=2,sort_keys=True))
    elif not sys.argv[1:]:
        for row in rows():
            print(emit(row))
    else:
        raise SystemExit("use --plan or no options")
