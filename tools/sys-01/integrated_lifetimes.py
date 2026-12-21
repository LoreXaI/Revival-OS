# SPDX-License-Identifier: GPL-3.0-or-later
"""QK-01 diagnostic only. Attribute receipts from the entire boot trace.
Only applicable without suspend, PID reuse, history rotation, or tied/clamped IDs.
A generation belongs to an enqueue interval, not necessarily to the process
that ultimately published it. Never infer the owner of the opposing lock.
"""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re
import struct

CASES = tuple(p+"-"+a for p in ("near","offset","standby") for a in ("ref","fan","web","both"))
HEALTH, EVENTS, PROTECTION = "revival-storage-health", "revival-storage-events", "storage-protection"
NS = 10**9


def need(ok, what):
    if not ok:
        raise ValueError(what)


def extract_case(folder):
    console = (folder/"console").read_bytes()
    text = console.decode().replace("\r","")
    raw = (folder/"events").read_bytes()
    need(text.count("QK_IDLE_DONE")==1 and "Kernel panic" not in text, "incomplete boot")
    marks = re.findall(r"^MARK (open|close) (\d+) \d+$", text, re.M)
    need([k for k,t in marks]==["open","close"], "missing boundaries")
    histories = re.findall(r"^QKH (.*)$", text, re.M)
    need(len(histories)==1, "history missing")
    history = json.loads(histories[0])
    # Publish only times, decisions and synthetic guest process IDs.
    keys = "id input_uptime evaluated current expired mode capacity_rc policy_match".split()
    rows = [{k:r[k] for k in keys} for r in history["receipts"]]
    traces = defaultdict(list)
    for line in text.splitlines():
        if line.startswith("QKS "):
            _,tick,pid,role,stage,*args = line.split()
            need(role in ("sample","thermal") and re.fullmatch(r"\d+\.\d\d",tick),"QKS")
            if stage in ("begin","admitted","submit","lock8","lock9"):
                traces[int(pid)].append([role,stage,*map(int,args)])
    birth, exits, images = {}, {}, defaultdict(list)
    last = -1
    for t,value,p,kind,name in struct.iter_unpack("<QQII24s",raw):
        tag = chr(kind)
        need(last<=t and tag in "FTWESX", "event ordering")
        last = t
        if tag in "FT":
            need(p not in birth, "PID reuse")
            birth[p]=(t,value)
        if tag=="E":
            need(p==value and p not in exits, "exec without identity")
            images[p].append((name.partition(b"\0")[0].decode("ascii"),t))
        if tag=="X":
            need(p not in exits, "duplicate exit")
            exits[p]=[t,value]
    children = defaultdict(list)
    for child, (t,parent) in birth.items():
        if any(name==PROTECTION for name,_ in images.get(child,())):
            children[parent].append(child)
    tasks = []
    for pid,cmd in images.items():
        sources = [(i,n) for i,(n,t) in enumerate(cmd) if n in (HEALTH,EVENTS)]
        if not sources:
            continue
        need(pid in birth and len(sources)==1, "source chain")
        i,source = sources[0]
        names = [name for name,t in cmd[i+1:]]
        need(names in ([],[PROTECTION]),"unexpected exec after source")
        probes = []
        for child in children[pid]:
            need(len(images[child])==1, "ambiguous lock child")
            probes.append([images[child][0][1],*exits.get(child,[None,None])])
        tasks.append(dict(pid=pid,source="health" if source==HEALTH else "events",
            start=cmd[i][1],enqueue=cmd[-1][1] if names else None,locks=probes,
            end=exits.get(pid),trace=traces.pop(pid,[])))
    need(not traces, "unmatched sampler")
    return dict(pins=[sha256(src).hexdigest() for src in (console,raw)],
                bounds=[int(t) for k,t in marks],trace_end=last,tasks=tasks,
                receipts=rows,tail=history["evaluated_id"])


def audit(case):
    lo,hi = case["bounds"]
    need(0<lo<hi<=case["trace_end"] and abs(hi-lo-300*NS)<NS//10,"clock")
    rows = case["receipts"]
    ids = [r["id"] for r in rows]
    need(0<len(rows)<32 and ids==sorted(set(ids)) and ids[-1]==case["tail"],"history coverage")
    need(all(0<r["input_uptime"]<=r["evaluated"] and r["id"]//NS<=r["evaluated"]
             for r in rows),"generation clock")
    pids, assigned = set(), {}
    counts, starts = Counter(), Counter()
    for task in case["tasks"]:
        pid, start, end = task["pid"], task["start"], task["end"]
        need(pid not in pids and 0<start<=case["trace_end"], "source identity")
        pids.add(pid)
        trace = task["trace"]
        if task["source"]=="events":
            need(not trace, "unexpected event annotations")
            role = "events"
        else:
            need(task["source"]=="health" and (trace or not end), "missing annotations")
            role = trace[0][0] if trace else "health-unidentified"
            need(role in ("sample","thermal","health-unidentified") and
                 all(x[0]==role for x in trace), "source changed")
        starts["pre" if start<=lo else "window" if start<=hi else "post"]+=1
        method = task["enqueue"]
        # A trace cut is neither a success nor a skip.
        if end is None:
            need(method is None, "unfinished enqueue cannot be assigned")
            counts[role+".censored"]+=1
            continue
        stop, raw = end
        need(start<=stop<=case["trace_end"] and raw in (0,75<<8), "source exit")
        prior = start
        codes = []
        for when,until,status in task["locks"]:
            need(until is not None and prior<=when<=until<=stop, "lock order")
            prior = until
            codes.append(status)
        if method is None:
            need(raw==75<<8 and codes in ([75<<8],[0,75<<8]), "unexplained skip")
            stage="lock8" if len(codes)==1 else "lock9"
            if role!="events":
                need(trace==[[role,"begin"],[role,stage,75]],"skip trace mismatch")
            counts[role+"."+stage+".rc75"]+=1
            continue
        need(codes==[0,0] and prior<=method<=stop, "admission order")
        matches = [r for r in rows if method<=r["id"]<=stop]
        need(len(matches)==1, "ambiguous enqueue lifetime")
        row = matches[0]
        need(row["id"] not in assigned, "receipt reused")
        if role!="events":
            need(trace==[[role,"begin"],[role,"admitted"],[role,"submit",row["input_uptime"]]],
                 "sampler stamp mismatch")
        assigned[row["id"]]=role
        counts[role+".receipt.rc"+str(raw>>8)]+=1
    need(sorted(assigned)==ids,"unmatched receipt")
    seen, reused, outside = set(),0,0
    for row in rows:
        key = row["input_uptime"]
        if assigned[row["id"]]=="events":
            if key in seen:
                reused+=1
            else:
                outside+=1
        else:
            seen.add(key)
    return dict(counts=dict(counts),exec_starts=dict(starts),receipts=len(ids),
                events_reusing_health_stamp=reused,events_without_prior_stamp=outside,
                expired=sum(r["expired"] for r in rows),superseded=sum(not r["current"] for r in rows),
                policy_mismatch=sum(not r["policy_match"] for r in rows),
                modes=dict(Counter(r["mode"] for r in rows)),
                capacity_codes=dict(Counter(str(r["capacity_rc"]) for r in rows)),
                max_input_age_s=max(r["evaluated"]-r["input_uptime"] for r in rows))


def extract(work):
    return {s:extract_case(Path(work)/s) for s in CASES}


def report(snapshot):
    need(set(snapshot)==set(CASES), "missing case")
    pins=[pin for r in snapshot.values() for pin in r["pins"]]
    need(len(set(pins))==len(pins)==2*len(CASES) and
         all(re.fullmatch(r"[a-f0-9]{64}",p) for p in pins),"duplicate or invalid source")
    return {"scope":"QK-01 boot trace including censored requests, not only MARK open-close",
            "fit":False,"cases":{s:audit(snapshot[s]) for s in CASES}}


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    source=parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--extract",type=Path)
    source.add_argument("--replay",type=Path)
    args=parser.parse_args()
    if args.extract:
        output=extract(args.extract)
        report(output)
    else:
        output=report(json.loads(args.replay.read_text()))
    print(json.dumps(output,indent=2,sort_keys=True))
