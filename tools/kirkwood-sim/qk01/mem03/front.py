# SPDX-License-Identifier: GPL-3.0-or-later
"""Diagnostic Pareto sets after the freeze. Never rank by p95 alone."""
import argparse
import gzip
import json
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median

from mem03.compare_notify import passed, write
from mem03.experiment import POLICIES, REFS, controls, design, replay
from mem03.notify import Check, Costs, Policy, Stream
from ram.study import check


def delta(point, ref):
    return point["cpu_ns"]-ref["cpu_ns"], point["app_p95"]-ref["app_p95"]


def dominate(other, pair):
    return other[0] <= pair[0] and other[1] <= pair[1] and other != pair


def frontier(raw, reserve):
    totals, by = defaultdict(Counter), defaultdict(list)
    with gzip.open(raw,"rt",encoding="ascii") as f:
        for x,line in zip(design(reserve),f,strict=True):
            obj = json.loads(line)
            check(x==obj["case"], "order")
            if not x["load"]:
                continue
            rows = obj["results"]
            # Exact equal progress and equal completed application count by
            # horizon. Exclude all policies delaying check completion vs busy.
            valid = {k:(r["cpu_ns"],r["app_p95"]) for k,r in rows.items()
                     if r["retired"]==rows["busy"]["retired"]
                     and r["app_done"]==rows["busy"]["app_done"]
                     and r["work_end_ns"]<=rows["busy"]["work_end_ns"]}
            progress = {k:(r["cpu_ns"],r["app_p95"]) for k,r in rows.items()
                        if r["retired"]>=rows["busy"]["retired"]
                        and r["app_done"]>=rows["busy"]["app_done"]
                        and r["work_end_ns"]<=rows["busy"]["work_end_ns"]}
            for k,a in rows.items():
                t = totals[k]
                t["N"] += 1
                t["matched"] += k in valid
                t["front_matched"] += k in valid and not any(
                    dominate(v,valid[k]) for v in valid.values())
                t["at_least"] += k in progress
                t["front_progress"] += k in progress and not any(
                    dominate(v,progress[k]) for v in progress.values())
                if k in REFS:
                    continue
                single = rows[controls(POLICIES[k])[0]]
                t["lost_progress"] += a["retired"] < single["retired"]
                t["zero_progress"] += not a["retired"]
                save = a["cpu_ns"] < single["cpu_ns"]
                good = save and passed(a,single)
                t["save_pass_single"] += good
                t["also_busy"] += good and passed(a,rows["busy"])
                t["also_scalar"] += good and passed(a,rows["scalar"])
                t["also_fast"] += good and passed(a,rows["fast"])
                t["also_both"] += good and passed(a,rows["scalar"]) and passed(a,rows["busy"])
                t["also_progress"] += good and a["retired"]>=single["retired"]
                t["irq_join"] += a["irqs"]<a["callbacks"]
                t["tasklet_join"] += a["cleanups"]<a["irqs"]
                per_stripe = (a["maintenance_cpu"]-a["scan_ns"])/a["callbacks"]
                for axis in ("cost","cesa","load","flow","shared"):
                    by[k,axis,str(x[axis])].append((*delta(a,single),int(good),a["callbacks"]/a["turns"],per_stripe))
    fields = ("N matched front_matched at_least front_progress lost_progress zero_progress save_pass_single "
              "also_busy also_scalar also_fast also_both also_progress irq_join tasklet_join").split()
    out = [dict(policy=k,**{v:t[v] if k not in REFS or v in fields[:5] else "NA"
                            for v in fields}) for k,t in totals.items()]
    slices = []
    for (k,axis,label), values in sorted(by.items()):
        costs,p95,good,groups,native = zip(*values)
        slices.append(dict(policy=k,axis=axis,value=label,N=len(values),
                           cpu_delta_ns_med=median(costs),p95_delta_ns_med=median(p95),
                           cpu_lower=sum(c<0 for c in costs),worse=sum(r>0 for r in p95),
                           save_pass_single=sum(good),actual_med=round(median(groups),4),
                           native_ns_med=round(median(native),3)))
    return out,slices


def irq_stress(root):
    # Synthetic critical sections, not CESA measurements. Same input in both
    # paths. A single descriptor callback may be imminent before submit #2.
    points = replay(root)
    for channel in ("dma0","dma1"):
        for i in range(3):
            for start in range(0,41000,1000):
                for duration in (0,5000,10000,20000,40000):
                    def attempt(latch):
                        inst = Check(Stream((0,0),(),0,()),Costs(),Policy(2,2,0,False,latch),
                                     points["cpu"][i], points[channel][i])
                        if duration:
                            inst.c.at(start,"foreign",lambda:inst.job("mask","irq",duration,lambda:None))
                        return inst.run()
                    a,b = attempt(False),attempt(True)
                    check(a["callbacks"] == b["callbacks"] == 2, "lost callback")
                    yield dict(channel=channel,rotation=i+1,start=start,mask=duration,
                               irqs=b["irqs"],cleanups=b["cleanups"],saved=a["cpu_ns"]-b["cpu_ns"],
                               end_delta=b["work_end_ns"]-a["work_end_ns"])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root",type=Path)
    cli.add_argument("folder",type=Path)
    a = cli.parse_args()
    for part in ("development","reserve"):
        summary, slices = frontier(a.folder/(part+".gz"), part=="reserve")
        write(a.folder,part+"-front",summary)
        write(a.folder,part+"-split",slices)
    samples = list(irq_stress(a.root))
    write(a.folder,"timing",samples)
    def timing():
        for d in sorted({r["mask"] for r in samples}):
            s = [r for r in samples if r["mask"]==d]
            yield dict(mask_ns=d,pairs=len(s),one_irq=sum(r["irqs"]==1 for r in s),
                       one_cleanup=sum(r["cleanups"]==1 for r in s),
                       max_saved_ns=max(r["saved"] for r in s),
                       worst_finish_delta_ns=max(r["end_delta"] for r in s))
    write(a.folder,"irq-phase",timing())
