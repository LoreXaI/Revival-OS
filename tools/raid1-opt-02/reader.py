#!/usr/bin/env python3
"""Describe Direct I/O timings, including missed slots. Not an admission."""
import argparse
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"raid1-opt-01"))
from custody import verify, need


def distribution(times):
    ordered = sorted(times)
    def pct(q):
        return ordered[(len(ordered)*q+99)//100-1]
    return dict(n=len(times), p50=pct(50), p95=pct(95) if len(times)>=20 else None,
                p99=pct(99) if len(times)>=100 else None, maximum=ordered[-1],
                over_16ms=sum(t>16_000_000 for t in times),
                over_100ms=sum(t>100_000_000 for t in times)) if times else dict(n=0)


def parse(blob, mode):
    requested, interval, budget = {"paced":(128,40_000_000,8_000_000_000),
                                   "continuous":(1024,0,10_000_000_000)}[mode]
    need(len(blob)<65536 and blob.endswith(b"\n"),"wire")
    lines = blob.decode("ascii").splitlines()
    start,header,*rest=lines
    need(start.startswith("START ") and header.split()[:2]==["md-read-load96-v1", mode], "header")
    status,n,count,origin = map(int, header.split()[2:])
    need(n==requested and 0<=count<=n and 0<=origin-int(start.split()[1])*10**6<=2*10**9, "dose")
    done = len(rest)==count+1 and rest[-1].startswith("DONE ")
    need(done or len(rest)==count, "lines")
    rows = []
    last = consumed = 0
    pread,late,service = [],[],[]
    for i,line in enumerate(rest[:count]):
        index,slot,a,b,state = map(int,line.split())
        need(index==i and slot==(i*interval if interval else last)
             and max(slot,last)<=a and a<budget, "order")
        rows.append([slot,a,b,state])
        late.append(a-slot)
        if state==1:
            need(interval and b==-1 and a-slot>=interval,"missed slot")
            continue
        need(state in (0,2,3,4) and a<=b and (not interval or a-slot<interval), "result")
        last = b
        if state==0:
            need(b<=budget, "late completion")
            consumed += 4096
            pread.append(b-a)
            service.append(b-slot)
        else:
            need(i==count-1 and status!=0, "terminal failure")
    if done:
        need(origin+last<=int(rest[-1].split()[1])*10**6+10**6,"finish")
    full = done and status==0 and len(pread)==requested
    return dict(mode=mode, all_completed=full, requested=n, delivered_B=consumed, unreported=n-count,
                status=status, missed=sum(r[-1]==1 for r in rows), rows=rows,
                fields=["due_ns","begin_ns","end_ns","state"], pread_ns=distribution(pread),
                dispatch_delay_ns=distribution(late), response_ns=distribution(service),
                elapsed_ns=last if full else None)


def measure(root,pin):
    verify(root,pin)
    plan = json.loads((root/"gate.json").read_bytes())["plan"]
    need(plan["input_sha256"]["md-read-load96.arm"]==
         "5126f8eb3a8a7532e4d151c59352c80ee1e104e461de837e30d454119629dee9","reader identity")
    from hashlib import sha256
    profile = plan["md_foreground"]
    pin_profile = sha256(json.dumps(profile,sort_keys=True,separators=(",",":"),allow_nan=False).encode("ascii")).hexdigest()
    need(pin_profile == plan["md_foreground_sha256"] ==
         "b7e8e3597c3a212eaf9993e91707536eb20b26f0c4cea36d399182f6f6d76903", "profile")
    report = parse((root/"worker-stdout").read_bytes(),profile["mode"])
    report.update(parent_sha256=pin, variant=plan["variant"], use="diagnostic")
    if (root/"worker-after.json").exists():
        a,b = [json.loads((root/("worker-"+s+".json")).read_bytes()) for s in ("before","after")]
        need(a["boot_sha256"]==b["boot_sha256"]==plan["identity"] and
             a["sync_action"]==b["sync_action"]=="check","bracket")
        t = b["uptime"]-a["uptime"]
        logical = [b["array_stat"][i]-a["array_stat"][i] for i in (0,1,2,6)]
        dose = (b["done_kib"]-a["done_kib"])/1024
        need(t>0 and dose>0,"MD progress")
        report.update(wider_seconds=t,wider_MiB=dose,wider_MiB_s=dose/t,
                      logical_reads_merges_sectors_written=logical)
    return report


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("archive",type=Path)
    cli.add_argument("pin")
    args=cli.parse_args()
    print(json.dumps(measure(args.archive,args.pin),indent=2))
