"""Reduce private serial recordings or replay the compact public tables."""
from pathlib import Path
from statistics import median
import json
import sys
import drains
from drains import report,require,stats,hist,p95
from experiment import base

SERIES={"grid":(4,12),"resume":(4,9),"ramp":(4,12),"target":(2,12)}
PLANS={
    "PLAN.md":("RESUME.md","0e462c112319bcdabe6dc266d5c5de684549a768de0c54b3a5fa7a136a384616"),
    "RAMP.md":("RAMP.md","c0cbc8cb07480f1307840345c0c90dd394f00f3ea9a6e76f1c3c52015e0e6817"),
    "RECHECK.md":("RECHECK.md","192f2e4c20a8fefcd9b66ac09bda43074fe553fac698598a7e0e2b78b0539635"),
    "TARGET.md":("TARGET.md","1b676eda89e28d7d6fa3123320b95ab5a412a62cdec4212a18144d31a5c362f2")}
HERE=Path(__file__).resolve().parent


def compact(root):
    for name,(private,pin) in PLANS.items():
        require(base.sha(HERE/name)==base.sha(root/private)==pin,"freeze")
    groups={k:report(root,k) for k in SERIES}
    keys=set()
    rows=[]
    for group in groups.values():
        for boot in group:
            for r in boot["rows"]:
                rows.append(r)
                keys.update(k for e in r.get("events",[]) for k in e)
    keys=sorted(keys)
    for r in rows:
        if "events" in r:
            r["events"]=[[e.get(k) for k in keys] for e in r["events"]]
    return dict(columns=keys,series=groups)


def ratios(r,ref):
    def delta(k):
        return round(100*(r[k]/ref[k]-1),3)
    speed=r["raid_MiB_s"]/ref["raid_MiB_s"]
    return dict(delta_pct={k:delta(k) for k in ("busy","p95_ms","max_ms","reader_ms","wall_ms","raid_MiB_s")},
                speed_match=abs(speed-1)<=.05,
                service=r["p95_ms"]<=ref["p95_ms"]*1.05 and r["reader_ms"]<=ref["reader_ms"]*1.05,
                raid=speed>=.95, cpu=r["busy"]<=ref["busy"]*.95)


def row(r,keys):
    require(sum(r["intervals_ns"])/1e6==r["reader_ms"] and
            len(r["intervals_ns"])==64 and p95(r["intervals_ns"])/1e6==r["p95_ms"],"p95")
    require(sum(r["reads"])==278272 and
            abs(r["raid_MiB_s"]*r["wall_ms"]-63937.5)<1e-6,"dose")
    ret={k:r[k] for k in ("policy","depth","post","probe","busy","wall_ms",
                          "reader_ms","p95_ms","max_ms","aligned_p95_ms")}
    for k in ("cpu_ms_MiB","reader_MiB_s","raid_MiB_s"):
        ret[k]=round(r[k],4)
    if not r["probe"]:
        return ret
    events=[dict(zip(keys,q,strict=True)) for q in r["events"]]
    live=[q for q in events if q["during"]]
    require(len(live)==r["drains_in_reader"] and len(events)==r["at_drain"],"drains")
    for q in events:
        require(q["drain_ns"]<=q["done_callback"]<=q["zero"]<=q["next_call_ns"],"order")
        if q["during"]:
            require((q["next_delivery_ns"]<=q["next_call_ns"])==bool(q["grants_before_call"]),"delivery")
    ret.update(live=len(live),after_reader=len(events)-len(live),
               delivered=sum(bool(q["grants_before_call"]) for q in live),
               calls_before_delivery=stats([q["calls_before_delivery"] for q in live]),
               skipped=r["skipped"],decisions=r["live"],first_detector=r["to_detector_blocks"],
               progress_100ms=[r["at_ms"][1],r["reader_at_ms"][1]],
               at_8MiB=r["at_MiB"][-1],drain_ms=r["reader_tail_ms"])
    if "ordinary" in r:
        ret.update(submit_end_p95_us=r["submit_to_end_us"]["p95"],
                   end_return_p95_us=r["end_to_return_us"]["p95"],
                   early_wake=sum(q["last_wake"] is not None and q["last_wake"]<q["zero"] for q in live),
                   states=hist(q["state_zero"] for q in live),
                   stages=hist(q["phase_zero"] for q in live),
                   first_task=hist(q["first"] for q in live if q["first"] is not None),
                   api=hist(q["api"] for q in live if q["api"] is not None),
                   poll=hist(q["poll"] for q in live if q["poll"] is not None))
        for k in ("service","entered_before_call","ended_before_call","read_returns_before_call","switch_in_action"):
            ret[k]=sum(bool(q[k]) for q in live)
    return ret


def summary(data):
    out=[]
    for g,(n,m) in SERIES.items():
        group=data["series"][g]
        require(len(group)==n,"series")
        for boot in group:
            require(len(boot["rows"])==m,"phases")
            for r in boot["rows"]:
                result=row(r,data["columns"])
                result.update(series=g,tag=boot["tag"],order=boot["mode"])
                for b in group:
                    if b["mode"]==boot["mode"]:
                        ref,=[t for t in b["rows"] if t["policy"]==r["policy"] and
                              t["probe"]==r["probe"] and t["depth"]==4 and t["post"]==0]
                        result["vs_"+b["tag"]]=ratios(r,ref)
                out.append(result)
    return out


if __name__=="__main__":
    cmd,name=sys.argv[1:]
    require(cmd in ("reduce","replay"),"command")
    if cmd=="reduce":
        print(json.dumps(compact(Path(name)),sort_keys=True,separators=(",",":")))
    else:
        print(json.dumps(summary(json.loads(Path(name).read_text())),sort_keys=True,indent=2))
