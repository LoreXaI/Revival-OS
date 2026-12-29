"""Offline v8 reduction. Never contacts a guest or a device."""
import sys
import json
from hashlib import sha256
from pathlib import Path
from statistics import median
from collections import Counter
import trial
import series
import drains
from drains import vector, require, phase, decode, base, p95

HERE = trial.HERE
ORDERS = ("start", "return")
ADAPT = (0, 4, 12, 15, 16, 17)
DOSE = 130944
V6 = HERE.parents[5] / "wiki/docs/testing/evidence/raid1-opt-01/v6/samples.json"


def audit(folder, name, order, design):
    receipts = json.loads((folder/"end.json").read_text())
    require(receipts == {f:base.sha(folder/f) for f in ("console","start.json")}, "seal")
    manifest = json.loads((folder/"start.json").read_text())
    pins = {s.split()[1]:s.split()[0] for s in (base.HERE/"modules.sha256").read_text().splitlines()}
    pin = "idle" if name == "credit" else "adapt"
    kernel = (HERE/(pin+".sha256")).read_text().splitlines()[-1].split()[0]
    kit = manifest["kit"]
    require(manifest["boot"]["kernel"] == kernel and manifest["mode"] == order and
            manifest["tag"] == "C4" and kit["raid1.ko"] == pins["C4.ko"] and
            kit["note"] == pins["C4.note"], "identity")
    expected = "".join(" ".join(map(str,row))+"\n" for row in design)
    require(kit["phases"] == sha256(expected.encode()).hexdigest(), "plan")
    raw = (folder/"console").read_text()
    for marker in ("FINISH rc=0","IDENTITY C4",f"VERIFIED C4 {order} raid1 2 1.0"):
        require(raw.count(marker) == 1, marker)
    head = dict(series=name, order=order, kernel=kernel, receipts=receipts,
                binaries={key:kit[key] for key in ("timeline","mix","measure","phases.sh") if key in kit})
    return raw, head


def capture(lines, plan, adaptive):
    post = plan[-1]
    # v6 validates the subset of hooks it knows. Check all real policy IDs first.
    alias = 4 if post in (4,13,16) else 0
    events = []
    mapped = list(lines)
    if plan[2]:
        n, = vector(lines[72], "EVENTS")
        for i in range(73,73+n):
            t,k,v = vector(lines[i],"E")
            events.append((t,k,v))
            if k == 7:
                require(v == post, "selector")
                mapped[i] = f"E {t} 7 {alias}"
    row = phase(mapped, (*plan[:-1],alias), True)
    row["post"] = post
    if not events:
        return row
    cuts = row.pop("events")
    row["cuts"] = [[c.get(key) for key in CUT] for c in cuts]
    row["signal"] = [[t,k,v] for t,k,v in events if k in (11,12,13) or k >= 50]
    require(len([1 for _,k,_ in events if k == 62]) == (len(cuts) if adaptive else 0), "coverage")
    require(len([1 for _,k,_ in events if k == 50]) == (len(cuts) if 10 <= post <= 16 else 0), "caps")
    return row


CUT = ("zero","resume","next_call_ns","phase_zero","phase_resume","service",
       "read_returns_before_call","grants_before_call","calls_before_delivery","during")


def ordinary(root,name,order):
    design = (trial if name == "credit" else series).matrix(order)
    raw, head = audit(root/name/(order+"C4"),name,order,design)
    require(head["binaries"]["timeline"] == "4f21a86aa876bc8e2c03acc5e3d836a2c78cc2f78a25947978dfbacb4865a659","reader")
    require([int(s.split()[1]) for s in raw.splitlines() if s.startswith("POST ")] == [p[-1] for p in design],"post")
    for i,r in enumerate(design,1):
        require(raw.count(f"PHASE {i} "+" ".join(map(str,r[:6]))+"\n")==1, "phase")
    lines = decode(raw)
    pos = [i for i,line in enumerate(lines) if line.startswith("RUN ")]+[len(lines)]
    require(len(pos)==len(design)+1 and not pos[0],"order")
    head["rows"] = [capture(lines[a:b],p,name=="adaptive") for a,b,p in zip(pos[:-1],pos[1:],design,strict=True)]
    return head


def mixed(root,order):
    design = [(post,kind) for post in ADAPT for kind in range(5)]
    if order == "return":
        design.reverse()
    raw, head = audit(root/"mix"/(order+"C4"),"mix",order,design)
    require(head["binaries"]["mix"]=="b867849b0111abf4a0e365166bfddf1dd5d683549ca7c92f27f9b28b215f661e","mixed reader")
    require(all(raw.count(s)==1 for s in ("MIXPASS","WRITER-PASS","[mq-deadline]")), "mixed")
    lines = [line.strip() for line in raw.splitlines() if line.strip()]
    require([vector(l,"CELL") for l in lines if l.startswith("CELL ")] == list(map(list,design)), "cells")
    head["rows"] = []
    for post,kind in design:
        i = lines.index(f"CELL {post} {kind}")+1
        if kind in (0,4):
            require(lines[i] == ("SLICE 700000 250000" if kind else "BEGIN check 130944"), "slice/dose")
            i += 1
        def edge(j):
            cpu = vector(lines[j].replace(" cpu "," "),"EDGE")
            disks = [vector(lines[j+n],label) for n,label in enumerate(("B","C"),1)]
            require(len(cpu)==11 and all(len(d)==17 for d in disks),"counters")
            return cpu, disks
        first, old = edge(i)
        last, new = edge(i+3)
        delta = [y-x for x,y in zip(first,last)]
        require(min(delta)>=0, "time")
        busy = sum(delta[1:4]+delta[6:9])
        sectors = [y[2]-x[2] for x,y in zip(old,new)]
        writes = [y[6]-x[6] for x,y in zip(old,new)]
        readers = 0 if not kind else 2 if kind == 2 else 1
        require(min(sectors)>=DOSE and sum(sectors)==2*DOSE+16384*readers, "traffic")
        if kind == 3:
            require(min(writes)>=16384, "writer")
        if kind:
            label,wall = vector(lines[i+6],"MIX")
            require(label==kind,"mix")
        else:
            wall,dur,mx,over,polls = vector(lines[i+6],"RESULT")
            require(dur==mx==over==0,"solo")
        require(0<wall<=delta[0], "wall")
        jobs = []
        for j in range(0 if not kind else 2 if kind in (2,3) else 1):
            ident,overlap,duration,*durations = vector(lines[i+7+j],"JOB")
            require(ident==j and overlap==64 and len(durations)==64 and
                    0<sum(durations)<=duration<=wall and min(durations)>0, "progress")
            jobs.append(dict(overlap=overlap,duration_ns=duration,intervals_ns=durations))
        head["rows"].append(dict(post=post, kind=kind, busy=busy, wall_ms=wall/1e6,
                                 reads=sectors,writes=writes,jobs=jobs))
    return head


def collect(root):
    boots = [ordinary(root,name,order) for name in ("credit","adaptive") for order in ORDERS]
    boots.extend(mixed(root,order) for order in ORDERS)
    return dict(columns=CUT,boots=boots,v6=base.sha(V6))



def retrospective():
    old = json.loads(V6.read_text())
    all_gaps, picked = [], []
    counts = Counter()
    for boot in old["series"]["ramp"]:
        if boot["tag"]!="C4":
            continue
        row, = [r for r in boot["rows"] if r["policy"]=="native" and r["depth"]==4 and not r["post"] and r["probe"]]
        o = row["ordinary"]
        seen = Counter()
        for vals in row["events"]:
            cut = dict(zip(old["columns"],vals))
            if not cut["during"]:
                continue
            counts["drains"] += 1
            if cut["phase_zero"] != "after_endio":
                continue
            j, = [i for i,(a,b) in enumerate(zip(o["complete"],o["read_return"])) if a<=cut["zero"]<b]
            seen[j] += 1
        counts["hits"] += sum(seen.values())
        counts["distinct"] += len(seen)
        counts["last_hits"] += seen[63]
        for j in range(63):
            a,b,c,d = o["complete"][j],o["read_return"][j],o["delivery"][j],o["submit"][j+1]
            all_gaps.append((b-a,c-b,d-c))
            if seen[j]:
                picked.append(all_gaps[-1])
    def describe(gaps):
        tot = list(map(sum,gaps))
        return dict(n=len(tot),median_ns=median(tot),p95_ns=p95(tot),
                    end_read_verify_next_ns=list(map(sum,zip(*gaps))),sum_ns=sum(tot))
    return dict(counts=counts,selected=describe(picked),all=describe(all_gaps))


def inspect(row, adaptive):
    ev = row["signal"]
    debt = 0
    pairs, marks = [], []
    event = Counter()
    for t,k,v in ev:
        event[k] += 1
        if k==60:
            require(v==1 and not debt,"double charge")
            debt = t
        if k==61:
            require(v==0 and 0<debt<=t,"early return")
            pairs.append((debt,t))
            debt = 0
        if k==62:
            require(v==int(bool(debt)), "balance at decision")
            marks.append((t,v))
    require(not debt and event[52]==event[53], "settlement")
    o = row["ordinary"]
    total = Counter()
    if adaptive:
        for a,b in pairs:
            ids = [j for j,(c,r) in enumerate(zip(o["complete"],o["read_return"])) if c<=a<=b<=r]
            require(len(ids)==1, "endio bracket")
            wakes = [t for t,k,v in ev if a<=t<=b and k==11]
            ins = [t for t,k,v in ev if a<=t<=b and k==13]
            total["wake"] += bool(wakes)
            total["switch_in"] += bool(ins)
            total["ordered"] += bool(wakes and ins and wakes[0]<=ins[0])
        total["marked"] = len(pairs)
        total["unmarked"] = 64-len(pairs)
    live = Counter()
    for i,vals in enumerate(row["cuts"]):
        q = dict(zip(CUT,vals))
        if adaptive:
            t,v = marks[i]
            require(q["resume"]<=t<=q["next_call_ns"],"handoff window")
        if not q["during"]:
            continue
        live["drains"] += 1
        live["after_endio"] += q["phase_zero"]=="after_endio"
        live["read_return"] += bool(q["read_returns_before_call"])
        live["delivery"] += bool(q["grants_before_call"])
        live["entered"] += bool(q["service"])
        if adaptive:
            live["owed"] += v
            live["owed_at_after_endio_resume"] += v and q["phase_resume"]=="after_endio"
            live["after_endio_resume"] += q["phase_resume"]=="after_endio"
            if v:
                a,b = [(a,b) for a,b in pairs if a<=t<=b][0]
                live["ack_before_call"] += b<q["next_call_ns"]
                # Count only strictly ordered timestamps. Report ties separately.
                live["selected_before_gate"] += any(a<u<t and k==13 for u,k,_ in ev)
                live["selection_ties"] += any(u in (a,t) and k==13 for u,k,_ in ev)
                live["selected_and_out"] += any(a<u<t and k==13 and any(a<=l<=u and f==11 for l,f,_ in ev) and
                    any(u<w<t and j==12 for w,j,_ in ev) for u,k,_ in ev)
    require(live["drains"]==row["drains_in_reader"], "cuts")
    caps = Counter(v//128 for t,k,v in ev if k==50)
    return dict(dio=total,live=live,armed=caps,gates=event[51],flush=event[52],
                submit_end_p95_us=row["submit_to_end_us"]["p95"],
                end_return_p95_us=row["end_to_return_us"]["p95"])


def metrics(row):
    x = dict(wall_ms=row["wall_ms"],busy=row["busy"],cpu_ms_MiB_check=10*row["busy"]*2048/DOSE,
             raid_MiB_s=DOSE/2048*1000/row["wall_ms"])
    if "jobs" in row:
        jobs = row["jobs"]
        if not jobs:
            return x
        for j,job in enumerate(jobs):
            intervals = job["intervals_ns"]
            dur = job["duration_ns"]/1e6
            m = dict(p95_ms=p95(intervals)/1e6,max_ms=max(intervals)/1e6,reader_ms=dur,reader_MiB_s=8000/dur)
            if row["kind"]==1:
                steady = [v for i,v in enumerate(intervals) if not i or i%8]
                m["without_paused_intervals_p95_ms"] = p95(steady)/1e6
                m["top4_after_pause"] = sum(i%8==0 and i>0 and v>=p95(intervals)
                                              for i,v in enumerate(intervals))
            if j:
                x["other"] = m
            else:
                x.update(m)
    else:
        x.update({k:row[k] for k in ("p95_ms","max_ms","reader_ms","reader_MiB_s")})
    return x


def compare(x,ref):
    def change(k):
        return 100*(x[k]/ref[k]-1)
    return {k:round(change(k),3) for k in x if k not in ("other","top4_after_pause")}


def screen(changes):
    return (len(changes)==2 and all(a["p95_ms"]<=-5 and a["reader_ms"]<=5 and
                                   a["raid_MiB_s"]>=-5 for a in changes)
            and not all(a["busy"]>5 for a in changes))


def summarize(data):
    require(data["v6"]==base.sha(V6) and tuple(data["columns"])==CUT, "source")
    stats = {}
    for boot in data["boots"]:
        name = boot["series"]
        for row in boot["rows"]:
            post = row["post"]
            label = name+str(row.get("kind",row.get("probe")))
            group = stats.setdefault(label,{}).setdefault(boot["order"],{})
            require(post not in group,"duplicate")
            group[post] = metrics(row)
            if row.get("probe"):
                group[post]["trace"] = inspect(row,name=="adaptive")
    result = {}
    for label,groups in stats.items():
        result[label] = {}
        for post in groups["start"]:
            cells = [groups[o][post] for o in ORDERS]
            delta = [[compare({k:v for k,v in x.items() if k!="trace"},groups[o][ref])
                      for o,x in zip(ORDERS,cells)] for ref in (0,4)]
            d = delta[0]
            accepted = screen(d) if label in ("credit0","adaptive0") else None
            result[label][post] = dict(samples=cells,vs_C4_pct=d,vs_R_pct=delta[1],screen=accepted,
                                       vs_R_screen=screen(delta[1]) if accepted is not None else None)
    return dict(v6=retrospective(),groups=result)


if __name__=="__main__":
    action, path = sys.argv[1:]
    require(action in ("collect","replay"),"action")
    value = collect(Path(path)) if action=="collect" else summarize(json.loads(Path(path).read_text()))
    print(json.dumps(value,sort_keys=True,separators=(",",":")))
