# SPDX-License-Identifier: GPL-3.0-or-later
"""Fixed QK-01 lot. Resolve storage-events from birth, exec and exit, never from bins alone."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re
import struct
from .storage_cost import CASES, GROUPS, need, report as check_prices

NS = 10**9
SCRIPT = "revival-storage-events"
PROTECT = "storage-protection"
SLOT = "- - readlink - grep - - readlink - - - ls awk mktemp mv".split()
BLOCK = ["-", "-"] + SLOT * 2 + ["mktemp", "mv"]
FIRST = ["-", "-"] + (SLOT[:11] + SLOT[-2:]) * 2 + ["mktemp", "mv"]
COLUMNS = ["parent_index", "birth_ns", "exit_ns", "rc", "cpu_ns", "exec_chain"]
PRICES = Path(__file__).resolve().parents[6] / "wiki/docs/testing/evidence/eth06/sata-v1/prices.json"


def extract(folder, source, script=SCRIPT):
    raw = (folder/"events").read_bytes()
    text = (folder/"console").read_bytes()
    need(sha256(raw).hexdigest()==source["trace_sha256"] and
         sha256(text).hexdigest()==source["console_sha256"], "raw identity")
    lo, hi = map(int, re.findall(rb"^MARK (?:open|close) (\d+) ", text, re.M))
    born, end, image, cpu = {}, {}, defaultdict(list), {}
    for t, value, pid, tag, name in struct.iter_unpack("<QQII24s",raw):
        if chr(tag) in "FT":
            need(pid not in born, "PID reuse")
            born[pid] = (value,t,chr(tag))
        elif tag==ord("E"):
            need(pid==value, "exec pid")
            image[pid].append(name.split(b"\0")[0].decode("ascii"))
        elif tag==ord("X"):
            end[pid] = (t,value)
        elif tag==ord("S"):
            cpu[pid] = value
    family, groups = {}, {}
    for pid,(parent,t,tag) in born.items():
        if script in image[pid] and lo<t<=hi:
            groups[pid]={}
            family[pid]=pid
        elif parent in family:
            family[pid]=family[parent]
        else:
            continue
        tree=groups[family[pid]]
        finish,code=end[pid]
        need(tag=="F" and lo<t<=finish<=hi and not code%256, "incomplete process")
        tree[pid]=[list(tree).index(parent) if tree else -1, t, finish, code//256,
                   cpu[pid], ",".join(image[pid]) or "-"]
    return [list(tree.values()) for tree in groups.values()]


def health(folder, source):
    trees=extract(folder, source, "revival-storage-health")
    return [dict(root=t[0][5], children=Counter(n[5] for n in t[1:])) for t in trees]


def health_contrast(a, b):
    # Compare every image including tasks with no exec, instead of guessing
    # that the aggregate difference came from one kind of invocation.
    need(len(a)==len(b)==10,"health count")
    for x,y in zip(a,b,strict=True):
        need(y["root"]==x["root"]+","+PROTECT, "submit in place")
        old,new=map(Counter,(x["children"],y["children"]))
        need(old-new==Counter({"flock":2,"mv":1}) and
             new-old==Counter({PROTECT:1}),"health child delta")
    return dict(submit_replacement=-len(a),external_mv=-len(a))



def check_case(trees, source, stock):
    need(len(trees)==5, "activation count")
    rows=[]
    previous=None
    for i,tree in enumerate(trees,1):
        for j,(parent,start,end,rc,cpu,exe) in enumerate(tree):
            need(start<=end and 0<=rc<=255 and cpu>=0 and
                 ((j==0 and parent==-1) or (0<=parent<j and
                  tree[parent][1]<=start<=tree[parent][2])),"ancestry")
        images=[x[5] for x in tree]
        root=tree[0]
        called=i>1
        need(images[0]=="sh,"+SCRIPT+(","+PROTECT if called and not stock else ""),
             "evaluator replacement")
        need(root[3]==(0 if called or stock else 75), "caller status")
        lock="flock" if stock else PROTECT
        need(images[4]==images[30 if called else 31]==lock and tree[4][3]==0 and
             tree[30 if called else 31][3]==(0 if called else (1 if stock else 75)), "first locks")
        # Children of crond can interleave with other trees. Locate lock 9 by image.
        locks=[x for x in tree if x[0]==0 and x[5]==lock]
        need(len(locks)==2, "locks")
        row=dict(index=i,tasks=len(tree),task_cpu_ns=sum(x[4] for x in tree),
                 root_rc=root[3],evaluator_child=images.count(PROTECT) if stock else 0,
                 replaced=called and not stock)
        rows.append(row)
        if not called:
            need(len(tree)==32 and not row["evaluator_child"],"first skip")
            continue
        if stock:
            need(images[-1]==PROTECT and tree[-1][0]==tree[-1][3]==0, "legacy evaluation")
            images=images[:-1]
        # Three successive direct substitutions after mount identity read
        # level, diskseq and uptime, before ensure_monitor. No guest suspend.
        need(images[31:40]==["readlink","-","-","awk","-","-","-","rm","rm"] and
             all(x[0]==x[3]==0 for x in tree[31:40]),"uptime bracket")
        start,end=tree[37][1:3]
        stamp=start//NS
        need(stamp==end//NS, "ambiguous integer uptime")
        age=None if previous is None else stamp-previous
        due=age is None or age>=60
        need(images[103:105]==["chmod","mv"],"trend end")
        if i==2:
            block=images[105:135]
            need(block==FIRST and images[135:]==
                 "- timeout,df awk - - - mktemp mv mktemp mv mktemp mv".split(),"initial publications")
            pos=105
        else:
            need(images[105:107]==images[-2:]==["ls","awk"],"deadline checks")
            block=images[107:-2]
            need(block in ([],BLOCK),"kernel sequence")
            pos=107
        need(bool(block)==due, "observed versus due")
        cost=0
        if block:
            section=tree[pos:pos+len(block)]
            need(section[0][3]==1 and section[1][0]==pos and all(x[3]==0 for x in section[1:]),
                 "counter status")
            for base in (pos+2,pos+2+(13 if i==2 else 15)):
                need(tree[base][0]==0 and all(x[0]==base for x in tree[base+1:base+8])
                     and tree[base+8][0]==0, "ata_member and sequence")
            previous=stamp
            cost=sum(x[4] for x in section)
        row.update(stamp_bracket_ns=[start,end],stamp_s=stamp,age_s=age,
                   kernel_branch=bool(block),kernel_tasks=len(block),kernel_child_cpu_ns=cost,
                   capacity_df=i==2)
    total=source["guest"]["events"]
    need(sum(r["tasks"] for r in rows)==total[0] and total[1]==0 and
         sum(r["task_cpu_ns"] for r in rows)==total[5] and
         sum(len(x[5].split(",")) for tree in trees for x in tree if x[5]!="-")==total[2],
         "price reconciliation")
    return rows


def report(data,prices):
    check_prices(prices)
    need(data["columns"]==COLUMNS and set(data["trees"])==set(CASES) and
         data["fit_allowed"] is False, "scope")
    for k,values in data["health"].items():
        need(k in CASES and sum(1+sum(x["children"].values()) for x in values)==
             sum(prices["cases"][k]["guest"][g][0] for g in GROUPS[:2]),"health totals")
    rows={k:check_case(v,prices["cases"][k],k.endswith("stock")) for k,v in data["trees"].items()}
    contrasts={}
    for name,l,r in [("idle",*CASES[:2]),("ram",*CASES[2:])]:
        a,b=[prices["cases"][k]["guest"] for k in (l,r)]
        delta={g:b[g][0]-a[g][0] for g in GROUPS}
        coverage=sum(y.get("kernel_tasks",0)-x.get("kernel_tasks",0)
                     for x,y in zip(rows[l],rows[r],strict=True))
        replacement=-sum(t["replaced"] for t in rows[r])
        need(delta["events"]==coverage+replacement,"unexplained births")
        hc=health_contrast(data["health"][l],data["health"][r])
        need(sum(hc.values())==delta["cron_health"]+delta["storage"],"health reconciliation")
        contrasts[name]=dict(task_delta=delta,health=hc,events_exec_delta=replacement,
            events_coverage_delta=coverage,remaining_delta=sum(delta.values())-coverage)
    return dict(cases=rows,contrasts=contrasts,block=Counter(BLOCK),
                fit_allowed=False,physical=False)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    source=p.add_mutually_exclusive_group(required=True)
    source.add_argument("--extract",type=Path)
    source.add_argument("--replay",type=Path)
    args=p.parse_args()
    prices=json.loads(PRICES.read_bytes())
    if args.extract:
        out=dict(columns=COLUMNS, fit_allowed=False,
                 health={k:health(args.extract/k,prices["cases"][k]) for k in CASES},
                 trees={k:extract(args.extract/k,prices["cases"][k]) for k in CASES})
        report(out,prices)
    else:
        out=report(json.loads(args.replay.read_bytes()),prices)
    print(json.dumps(out,sort_keys=True,indent=None if args.extract else 2))
