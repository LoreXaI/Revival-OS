# SPDX-License-Identifier: GPL-3.0-or-later
"""Conditional break-even and service analysis. No inferred device timings."""
import argparse
import json
from pathlib import Path


def distance(a,b):
    """Bounds in ns given two valid same-clock availability intervals."""
    if any(len(x)!=2 or not (0 <= x[0] <= x[1]) for x in (a,b)):
        raise ValueError("timing")
    return max(0,a[0]-b[1],b[0]-a[1]),max(a[1]-b[0],b[1]-a[0])


def fit(cases):
    def steps(a,b):
        return cases[f"{a}+{b}"]["reference"]["arm_steps"]
    command = steps(2,0)-steps(1,0)
    port = steps(1,1)-steps(2,0)
    irq = steps(1,0)-command-port
    for key, modes in cases.items():
        a,b = map(int,key.split("+"))
        ports = bool(a)+bool(b)
        for v in modes.values():
            if (v["mmio_r"],v["mmio_w"]) != (1+bool(ports)+2*ports,bool(ports)+ports):
                raise ValueError("different MMIO")
        if ports and steps(a,b)!=irq+ports*port+command*(a+b):
            raise ValueError("non-additive reference")
    return dict(nonempty_handler=irq,nonempty_port=port,command=command)


def delay(start,demand,blackouts):
    """One always-ready CPU job; service is preemptible, arrivals independent."""
    now = start
    for t,width in blackouts:
        if now>=t+width:
            continue
        if now+demand<=t:
            break
        demand -= max(0,t-now)
        now = t+width
    return now+demand-start


def service(fixed, variable, restore, demand):
    # Synthetic period, not an extrapolation from mdstat. Two ports, one reply each.
    period=3300
    a = fixed + variable + restore
    b = fixed + 2*variable + restore
    if not (0 < a < 25 and 0 < b < period-25 and 0 < demand <= period//2):
        raise ValueError("overlap")
    controls=[(k*period+off,a) for k in (0,1) for off in (0,25)]
    grouped=[(k*period+25,b) for k in (0,1)]
    def describe(spans):
        values=sorted(delay(t,demand,spans) for t in range(period))
        return dict(mean_us=round(sum(values)/period,4),p99_us=values[(99*period-1)//100],
                    max_us=max(values),longest_block_us=max(w for _,w in spans))
    return dict(period_us=period,gap_us=25,fixed_us=fixed,per_port_and_reply_us=variable,
                assumed_rewarm_per_interruption_us=restore,job_us=demand,
                A=describe(controls),B=describe(grouped),
                saved_pp=round(100*(2*a-b)/period,4))


def analyze(arm,check):
    reference=fit(arm["cases"])
    # Model assumes 50% of all storage IRQs really avoidable. CPU frequency nominal.
    goal=check["physical"]["duration_us"]*.01/(check["physical"]["storage_irq"]*.5)
    sensitivity=[]
    for cpi in (1,4,10):
        for other in (0,5,10):
            residual=goal-reference["nonempty_handler"]*cpi/1600-other
            sensitivity.append(dict(assumed_cycles_per_step=cpi,other_saved_us=other,
                needed_main_plus_ack_flush_us=round(residual,4),
                average_needed_per_read_if_write_hidden_us=round(residual/2,4)))
    return dict(schema="sata96-sensitivity-1",reference_steps=reference,
                us_for_1pp_at_half=round(goal,5),nominal_cycles_at_1600MHz=round(goal*1600),
                sensitivity=sensitivity, service=[service(5,10,c,d) for c in (0,5) for d in (4,500)],
                caution="Independent illustrative timing parameters. No measurement of cycles, PCIe stalls, cache misses, drive, SMB or IRQ cost.")


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("folder",type=Path)
    folder=cli.parse_args().folder
    print(json.dumps(analyze(*(json.loads((folder/name).read_text()) for name in
                               ("arm.json","comparison.json"))),sort_keys=True,indent=2))
