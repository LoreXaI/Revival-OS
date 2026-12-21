# SPDX-License-Identifier: GPL-3.0-or-later
"""Replay QK-01 service demand. Never infer physical cost from guest time."""
from collections import Counter
import json
from pathlib import Path
from statistics import median
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[4]))
from core.clock import Clock
from .reduce import FIELDS, WINDOWS, CUTS, require, NS
from .matrix import GROUPS, CASES, FILTERS
from ..protocol.ordinary import report as ordinary

def total(rows):
    return [sum(col) for col in zip(*rows.values(),strict=True)] if rows else [0]*len(FIELDS)

def check(data):
    require(data["schema"]=="eth06-idle-traces-v1" and data["fit_allowed"] is False
            and data["physical"] is False and data["fields"]==FIELDS and data["groups"]==GROUPS,"scope")
    cases=data["cases"]
    require(set(cases)==set(CASES)|{"auto-full","auto-faster","auto-only-web"},"design")
    require(len({c["trace_sha256"] for c in cases.values()})==len(cases),"duplicate trace")
    for name,c in cases.items():
        spec=name.removeprefix("auto-")
        require((c["mask"],c["mc"],c["shift"])==CASES[spec]
                and c["filter"]==FILTERS.get(spec,"all"),"condition")
        require(set(c["windows"])==set(WINDOWS),"windows")
        require(len(c["creation_deltas"])==len(c["marker_ns"])==len(CUTS)
                and c["creation_deltas"][0]==c["marker_ns"][0]==0,"marker count")
        points=dict(zip(CUTS.values(),c["creation_deltas"],strict=True))
        for t,sec in zip(c["marker_ns"],CUTS.values(),strict=True):
            require(abs(t-sec*NS)<NS//10,"clock")
        for w,(a,b) in WINDOWS.items():
            rows=c["windows"][w]
            for row in rows.values():
                require(len(row)==6 and all(type(v) is int and v>=0 for v in row),"bad counter")
            require(sum(total(rows)[:2])==points[b]-points[a],"task conservation")
        detailed=spec in {"full","full2","faster","hot","cool"} or name.startswith("auto-")
        require(("birth_bins" in c)==detailed,"phase coverage")
        require(("cycles" in c)==bool(c["mask"]&1),"cycle coverage")
        require(all(k.endswith("/0") for k in c["exit_codes"]),"service error")
        if "birth_bins" in c:
            for g,row in c["windows"]["300"].items():
                bins=c["birth_bins"].get(g,[0]*300)
                require(len(bins)==300 and all(type(v) is int and v>=0 for v in bins)
                        and sum(bins)==sum(row[:2]),"service birth bins")
                require(sum(c["exec_by_service"].get(g,{}).values())==row[2],"exec conservation")
            require(set(c["birth_bins"])<=set(c["windows"]["300"]),"unknown service")
        for duration,births,wait,speed in c.get("cycles",[]):
            require(duration>wait>0 and births in (15,31) and speed in ("32","33","34","35"),"PIC")
    return cases

def schedule(clock,case,on_batch,offset_ns=0):
    """Emit 1 s guest creation batches. No estimated service times or assumed CPU cost."""
    for group,bins in sorted(case["birth_bins"].items()):
        for i,count in enumerate(bins):
            if count:
                clock.at(offset_ns+(i+1)*NS,"births",lambda g=group,n=count:on_batch(g,n),
                         resource="guest."+group)

def playback(case):
    clock=Clock()
    bins=[0]*300
    storage=[0]*300
    def add(group,count):
        i=clock.now//NS-1
        bins[i]+=count
        if group in ("storage","cron_health"):
            storage[i]+=count
    schedule(clock,case,add)
    clock.run(300*NS)
    require(clock.stopped is None and sum(bins)==case["creation_deltas"][-1],"calendar")
    return bins,storage

def phase(bins,first,tail):
    # All one-second offsets. The last three seconds follow the eight, never resampled.
    pairs=[(sum(bins[i:i+8]),sum(bins[i+8:i+11])) for i in range(len(bins)-10)]
    require(len(pairs)>0,"no pairs")
    return dict(n=len(pairs),exact=pairs.count((first,tail)),
                jointly_at_least=sum(a>=first and b>=tail for a,b in pairs),
                ranges=[[min(seq),median(seq),max(seq)] for seq in zip(*pairs)],
                initial=list(pairs[0]))

def report(data,baseline):
    cases=check(data)
    stand=ordinary(baseline)["ord-1"]
    ref=[stand[w]["task_creations"] for w in ["quiet","tail"]]
    result=dict(schema="eth06-idle-replay-v1",fit_allowed=False,physical_cpu_transfer=False,
                target=ref,cases=len(cases),checks=len(cases)*len(WINDOWS),
                fields=FIELDS,comparisons={},phases={},cycles={},totals={})
    for name,c in cases.items():
        result["totals"][name]={w:total(rows) for w,rows in c["windows"].items()}
        if "birth_bins" in c:
            bins,storage=playback(c)
            row=result["phases"][name]=phase(bins,*ref)
            # Sensitivity only. Absence of new children does not prove a stable publication.
            quiet=[i for i in range(row["n"]) if not any(storage[i:i+11])]
            row["no_health_births"]=dict(n=len(quiet),jointly_at_least=sum(
                sum(bins[i:i+8])>=ref[0] and sum(bins[i+8:i+11])>=ref[1] for i in quiet))
        if "cycles" in c:
            cycles=c["cycles"]
            result["cycles"][name]=dict(n=len(cycles),period_ns=median(x[0] for x in cycles),
                cached=sum(x[1]==15 for x in cycles),checked=sum(x[1]==31 for x in cycles),
                actuator_span_ns=median(x[2] for x in cycles),speed_hex=Counter(x[3] for x in cycles),
                command_by_births=Counter(f"{x[3]}/{x[1]}" for x in cycles))
    for group in GROUPS:
        # Keep the paired conditions separate. No additive cost assumption.
        result["comparisons"][group]=[
            sum(result["totals"][n]["300"][:2]) for n in ("only-"+group,"full","without-"+group)]
    return result

if __name__=="__main__":
    print(json.dumps(report(*(json.loads(Path(x).read_bytes()) for x in sys.argv[1:])),indent=2,sort_keys=True))
