# SPDX-License-Identifier: GPL-3.0-or-later
"""Deterministic sensitivity of SATA-02 to consumer dispatch lag.

CLI emits CSV to stdout, or JSON witnesses with --witnesses. Scripts and
selections come solely from sata.sweep. No physical input or calibration.
"""
import argparse
from collections import Counter, defaultdict
import csv
import json
import sys

if __package__:
    from . import sata
else:
    import sata

DISPATCH = (0, 1, 20, 250)
ARM = "oneshot"
METRICS = (
    "first",          # first R/W issue -> first delivered R/W notice or R/W counter
    "notice",         # own R/W issue -> usable own delivery, if any
    "hint",           # target R/W issue -> own delivered notice or counter
    "done",           # target R/W issue -> supplied I/O completion
    "seen",           # completion -> first sampled counter (no per-IO attribution)
    "probe",          # target R/W issue -> first successful ATA regardless of state
    "confirmed",      # hidden power change -> first matching ATA before next change
    "vs_light",       # paired change delay, policy minus light30
)


def check(ok, message):
    if not ok:
        raise ValueError(message)


def observations(run):
    """Audit generation and ordering. Never infer a completion from a notice."""
    rows = run["log"]
    check(all(a["t"] < b["t"] for a,b in zip(rows,rows[1:])), "clock")
    polls = [p for p in rows if not p.get("skip")]
    success = [p for p in polls if p["ata"] and p["known"] != "unknown"]
    delay = run["input"]["dispatch_ms"]
    values = {k: [] for k in METRICS}
    dispatches = {p["t"] for p in polls if p["event"]}
    first, any_hint = None, []
    for req in run["issued"].values():
        rw = req["kind"] in ("issue", "lost")
        latched = req.get("latched", False)
        check(not latched or (run["policy"] == ARM and req["kind"] == "issue"),
              "non-R/W notice")
        if not rw:
            check("counter_seen" not in req, "non-R/W completion evidence")
            continue
        t, g = req["issue"], req["generation"]
        if first is None:
            first = (t,g)
        done, seen, first_ata = (req.get(k) for k in ("done", "counter_seen", "ata_after_issue"))
        check(done is None or t <= done, "completion precedes issue")
        probe = next((p["t"] for p in success if p["generation"] == g and p["t"] >= t), None)
        check(first_ata == probe, "ATA witness")
        observed = next((p["t"] for p in polls if p["generation"] == g
                         and done is not None and p["t"] >= done), None)
        check(seen == observed, "completion witness")
        if seen is not None:
            check(any(p["t"] == seen and p["changed"] for p in polls), "unchanged counter")
        hints = [seen] if seen is not None else []
        notice = None
        if latched and any(p["t"] == t+delay and p["generation"] == g and p["event"]
                           for p in polls):
            hints.append(t+delay)
            dispatches.remove(t+delay)
            notice = delay
        if g == first[1]:
            any_hint.extend(hints)
        values["notice"].append(notice)
        values["hint"].append(min(hints)-t if hints else None)
        values["done"].append(done-t if done is not None else None)
        values["seen"].append(seen-done if seen is not None else None)
        values["probe"].append(first_ata-t if first_ata is not None else None)
    if first is not None:
        values["first"].append(min(any_hint)-first[0] if any_hint else None)
    check(not dispatches, "dispatch without matching latch")
    changes = run["changes"]
    for i, x in enumerate(changes):
        stop = changes[i+1]["t"] if i+1 < len(changes) else run["input"]["end"] + 1
        found = next((p["t"] for p in success if p["generation"] == x["generation"]
                      and x["t"] <= p["t"] < stop and p["known"] == x["state"]), None)
        check(x.get("confirmed") == found, "unwitnessed power state")
        values["confirmed"].append(found-x["t"] if found is not None else None)
    return values


def distribution(sample):
    data = sorted(t for t in sample if t is not None)
    n = len(data)
    result = {"n":n, "missing":len(sample)-n}
    for key,p in (("min",0),("p50",50),("p95",95),("max",100)):
        result[key+"_ms"] = data[max(0,(n*p-1)//100)] if data else None
    return result


def summarize(rows):
    """Compare by exact script and transition index, not by nearest latency."""
    groups = defaultdict(list)
    for name,(full,base,trial) in rows:
        check(full["input"] == base["input"] == trial["input"], "script mismatch")
        b = observations(base)
        for run in (full,base,trial,*(sata.simulate(policy=ARM,
                     **dict(trial["input"],dispatch_ms=d)) for d in DISPATCH[1:])):
            params = run["input"]
            key = name,run["policy"],params["dispatch_ms"]
            v = b.copy() if run is base else observations(run)
            pairs = list(zip(v["confirmed"],b["confirmed"],strict=True))
            v["vs_light"] = [t-u if t is not None and u is not None else None for t,u in pairs]
            cost = Counter({k:run["counts"][k] for k in ("callback","dispatch","ata","full","light")})
            cost["newly_seen"] = sum(t is not None and u is None for t,u in pairs)
            cost["newly_missed"] = sum(t is None and u is not None for t,u in pairs)
            cost["both_missed"] = sum(t is None and u is None for t,u in pairs)
            groups[key].append((v,cost,params["bus"]))
    for (name,policy,d),group in sorted(groups.items()):
        row = dict(scenario=name, policy=policy, dispatch_ms=d if policy==ARM else None,
                   scripts=len(group))
        check(sum(bus=="soc" for _,_,bus in group)*2 == len(group), "unbalanced bus labels")
        for k in METRICS:
            vals = [x for v,_,_ in group for x in v[k]]
            row.update({k+"_"+field:y for field,y in distribution(vals).items()})
            if k=="vs_light":
                for label,sign in (("earlier",-1),("same",0),("later",1)):
                    row[label] = sum((x>0)-(x<0)==sign for x in vals if x is not None)
        row.update({k:sum(c[k] for _,c,_ in group) for k in group[0][1]})
        yield row


def witnesses():
    """Additional boundary probes, excluded from sweep distributions."""
    tests = []
    # In the gate sensitivity the competing work is assumed to exclude a
    # specific visit. This is a declared intervention, not an observed lock.
    # (name, ATA-only control slot, edge, completion, skip control, skip hook)
    conditions = (
        ("early",30000,30000,30500,(),()),
        ("common_skip",30000,30000,30500,(30000,),(30000,)),
        ("long_inflight",15000,15000,45000,(),()),
        ("deadline",0,60000,60500,(),()),
        ("blocked_deadline",0,60000,60500,(),(60000,)),
    )
    for d in DISPATCH:
        for name,cron,edge,done,skip_base,skip_hook in conditions:
            events = [(edge-d-1,"issue:a"),(edge,"up"),(done,"done:a")]
            pair = []
            for policy,skip in (("light30",skip_base),(ARM,skip_hook)):
                run = sata.simulate(events,policy,cron=cron,dispatch_ms=d,skipped=skip)
                pair.append(dict(policy=policy,observations=observations(run),
                                 log=[p for p in run["log"] if edge-1 <= p["t"] <= edge+45000]))
            tests.append(dict(case=name,dispatch_ms=d,cron_ms=cron,events=events,pair=pair))
    return tests


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--witnesses",action="store_true")
    if parser.parse_args().witnesses:
        print(json.dumps(witnesses(),indent=2,sort_keys=True))
    else:
        rows=list(summarize(sata.sweep()))
        out=csv.DictWriter(sys.stdout,fieldnames=rows[0],lineterminator="\n")
        out.writeheader()
        out.writerows(rows)
