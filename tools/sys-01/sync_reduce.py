# SPDX-License-Identifier: GPL-3.0-or-later
"""QK-01 diagnostic reduction. Do not equate time of publication and disk sample."""
from collections import Counter
import json
from pathlib import Path
import re
import sys
import struct
from sync_trial import CASES, ARMS


def need(ok, label):
    if not ok:
        raise ValueError(label)


def extract(folder, arm):
    from eth06.observer.idle import reduce
    c = reduce.analyze(folder, 2047, True, fan_reads=arm == "opt")
    text = (folder/"console").read_text().replace("\r", "")
    need("QK_AUTO_READY" in text and text.count("/usr/sbin/lighttpd -D -f /run/")==2, "web")
    marks = {s:int(t) for s,t in re.findall(r"^MARK (\w+) (\d+) \d+$", text, re.M)}
    # Keep centisecond resolution for the sampler and whole uptime seconds
    # for the fan. Do not splice a boundary observation into a complete period.
    lines = [line for line in text.splitlines() if line.startswith(("QKS ", "QKF ", "QKR "))]
    events = [t for t in (int(t) for t in re.findall(r"^ACT (\d+) ", text, re.M))
              if marks["open"] < t <= marks["close"]]
    event_ids = {int(line.split()[2]) for line in lines if " events acquired" in line}
    exits = {}
    for t, _, pid, kind, _ in struct.iter_unpack("<QQII24s", (folder/"events").read_bytes()):
        if kind == ord("X") and pid in event_ids:
            exits[str(pid)] = t
    return dict(event_exit_ns=exits,lines=lines, bounds_ns=[marks["open"],marks["close"]],
                tasks=c["creation_deltas"][-1], pic_ns=events,
                pic_cycles=len(c["cycles"]), exits=c["exit_codes"],
                source_digests=[c["console_sha256"], c["trace_sha256"]],
                pins=json.loads((folder.parent/("input-"+folder.name)/"pins.json").read_text()))


def reduce_case(row, arm):
    a,b = row["bounds_ns"]
    need(abs(b-a-300_000_000_000)<100_000_000, "duration")
    need(len(row["pic_ns"])>40 and row["pic_cycles"]>40 and
         all(a<x<y<=b for x,y in zip(row["pic_ns"],row["pic_ns"][1:])), "pic")
    runs, calls, fan, access = {}, [], {}, {}
    overlaps = []
    event_spans = []
    for line in row["lines"]:
        tag, t, *data = line.split()
        if tag in ("QKF", "QKR"):
            dest = fan if tag=="QKF" else access
            need(int(t) not in dest, "duplicate fan")
            dest[int(t)]=data
        else:
            need(tag=="QKS" and re.fullmatch(r"[0-9]+\.[0-9]{2}",t),"time")
            ns=int(t.replace(".",""))*10_000_000
            pid, source, op, *args=data
            if source=="events":
                if a<ns<=b:
                    calls.append(op)
                    if op=="acquired" and pid in row["event_exit_ns"]:
                        event_spans.append((ns,row["event_exit_ns"][pid]))
                continue
            need(source in ("sample","thermal"),"request")
            if op=="begin":
                need(pid not in runs, "pid reuse")
                runs[pid]=[]
            need(runs[pid] or op=="begin", "missing begin")
            need(op in ("begin","busy","claim","admitted","power","smart","disk","published",
                        "commit","evaluated","end","skipped","delegated"), "unknown outcome")
            runs[pid].append((ns,source,op,args))

    tally = Counter()
    done, delegated, receipts = [], set(), set()
    for pid, run in runs.items():
        first, source, _, _ = run[0]
        if not a<first<=b:
            continue
        tally["requests_"+source]+=1
        ops = [op for ns,s,op,args in run if ns<=b]
        if ops[-1] not in ("skipped","delegated","end"):
            need(first>b-30_000_000_000,"unexplained missing terminal status")
            tally["cut"]+=1
            continue
        need(all(s==source and first<=ns<=b for ns,s,op,args in run), "span")
        for ns,s,op,args in run:
            if op=="busy":
                need(args[0] in ("raid","sample") and args[1] in ("1","2"),"lock")
                tally["busy_"+args[0]]+=1
                if args[0]=="raid":
                    # The trace marks a decision after the kernel operation.
                    # Overlap with the service lifetime is not lock ownership.
                    overlaps.append(any(left+10_000_000 < ns and ns+10_000_000 < right
                                        for left,right in event_spans))
            if op in ("power","smart"):
                tally[op]+=1
            if op=="claim":
                need(arm=="central" and args[0] in runs,"claim")
                if args[0]!=pid:
                    receipts.add(args[0])
            if op=="disk":
                tally["disk_"+args[-1]]+=1
            if op=="evaluated":
                tally["evaluation_rc_"+args[0]]+=1
        if ops[-1] in ("skipped","delegated"):
            tally[ops[-1]]+=1
            need("admitted" not in ops and ("busy" in ops or ops[-1]=="delegated"),"skip")
            if ops[-1]=="delegated":
                delegated.add(pid)
            continue
        need(ops.count("published")==ops.count("admitted")==ops.count("evaluated")==1 and
             ops.index("published")<ops.index("evaluated") and ops.count("disk")==2,"stages")
        need(ops.count("commit")==int(arm=="central"),"generation")
        need([args[0] for _,_,op,args in run if op=="disk"]==["0","1"], "role")
        if arm=="central":
            need(ops.index("published")<ops.index("commit")<ops.index("evaluated"),"order")
            need(sum(args==[pid] for _,_,op,args in run if op=="claim")==1, "self")
        stamp = int(run[ops.index("published")][3][0])
        done.append(stamp)
        tally["completed_"+source]+=1
        tally["recovered"]+=int("busy" in ops)
    need(receipts==delegated, "unconfirmed merge")
    need(len(done)>1, "coverage")
    need(tally["requests_thermal"]+tally["requests_sample"]==len(done)+tally["skipped"]+
         tally["delegated"]+tally["cut"],"conservation")
    need(tally["evaluation_rc_0"]==len(done),"evaluator call")
    need(tally["power"]<=2*len(done), "excess power")
    ages, samples = [], []
    for now,outcome in access.items():
        if not a<now*10**9<=b:
            continue
        need(outcome in (["ok"],["fallback"]), "fan outcome")
        tally["fan_"+outcome[0]]+=1
        if now not in fan:
            need(outcome==["fallback"],"missing cache")
            continue
        stamp,power0,x,power1,y=fan[now]
        age=now-int(stamp)
        ages.append(age)
        if outcome==["ok"]:
            need(0<=age<=75,"stale publication accepted")
        for power,value in ((power0,x),(power1,y)):
            if power=="spinning" and value!="null":
                samples.append(now-int(value))
            else:
                tally["no_current_attribute"]+=1
    need(all(now in access for now in fan if a<now*10**9<=b-5*10**9), "lost fan outcome")
    need(len(ages)>30, "fan coverage")
    return dict(raid_busy_during_events=sum(overlaps),complete_publications=len(done),
                slots_without_power_command=2*len(done)-tally["power"],counts=dict(tally), tasks=row["tasks"], events=dict(Counter(calls)),
                max_publication_age_s=max(ages), max_spinning_sample_age_s=max(samples,default=None),
                max_internal_stamp_gap_s=max(y-x for x,y in zip(sorted(done),sorted(done)[1:])),
                pic_cycles=row["pic_cycles"], max_internal_pic_gap_ns=max(
                    y-x for x,y in zip(row["pic_ns"],row["pic_ns"][1:])))


def report(rows):
    need(set(rows)==set(CASES), "matrix")
    out={}
    for name,(profile,arm) in CASES.items():
        cell=reduce_case(rows[name],arm)
        need((profile=="standby") == (cell["max_spinning_sample_age_s"] is None),"power profile")
        out[name]=cell
    return out


if __name__=="__main__":
    path=Path(sys.argv[1])
    output = report(json.loads(path.read_text())) if path.is_file() else {
        name:extract(path/name,arm) for name,(_,arm) in CASES.items()}
    print(json.dumps(output,indent=2,sort_keys=True))
