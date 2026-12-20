#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent arithmetic review of the P1 exchange. Never starts jobs on the appliance."""
import argparse
from collections import Counter
import csv
from hashlib import sha256
import json
from pathlib import Path


def check(ok, label):
    if not ok:
        raise ValueError(label)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def diagnostic(row, case):
    p = row["p1"]
    reuse = row["tx_profile"] == "reuse"
    hw = row["provider_requested"] == "afalg"
    check(row["provider"] == ("cesa" if hw else "nettle") and row["cesa_ops"] == (137 if hw else 0)
          and row["fallback_ops"] == 0 and p["log_complete"] and p["route_verified"], "route")
    check(row["smb_bytes"] == 16*2**20 and row["tx_message_bytes_histogram"] == {"122960":136,"65616":1}
          and p["calls"]==137 and p["maps"]==int(reuse) and p["reuses"]==(136 if reuse else 0)
          and p["realloc_requests"]==(137 if reuse else 411)
          and row["explicit_copy_bytes"]==33576352 and p["extra_wipe_bytes"]==(16790368 if reuse else 0),
          "model")
    for group in (p["first"],p["thread"]):
        if reuse:
            check([sum(values[i] for k,values in group.items() if k!="total") for i in (0,1)]==group["total"],
                  "phase sum")
    if case:
        with (case/"p1.csv").open() as fo:
            raw=list(csv.reader(fo))
        routes=["new"]+["reuse"]*136 if reuse else ["stock"]*137
        check(Counter(line[1] for line in raw)==Counter(row["tx_message_bytes_histogram"])
              and [line[0] for line in raw]==routes and all(len(line)==15 and line[2]=="0" for line in raw),
              "raw activity")
        for label,lines in (("first",raw[:1]),("thread",raw)):
            def difference(a,b):
                return [sum(int(v[b+i])-int(v[a+i]) for v in lines) for i in (0,1)]
            expected={"total":difference(3,13)}
            if reuse:
                for i,k in enumerate(("setup","gather","provider","scatter","cleanup")):
                    expected[k]=difference(3+2*i,5+2*i)
            check(expected==p[label],"counter delta")
    return p["thread"]["total"]


def fixed(row,case):
    w = row["worker"]
    a,b=w["points"]
    check(w["worker_continuous"] and row["provider"] is None and row["useful_ns"]==60*10**9
          and row["coverage_ns"]==row["useful_ns"],"timed coverage")
    for k in ("user","system","minflt","majflt"):
        check(b[k]-a[k]==w[k]>=0,"worker delta")
    check((w["user"]+w["system"])*10**7==row["worker_cpu_ns"], "worker CPU")
    n=0
    for i,g in enumerate(row["gets"],1):
        size = g["sink_bytes"]
        check(g["pending_requests"]==0 and size==g["contiguous_bytes"]==g["completed_bytes"]
              and 0<=g["flushed_ns"]-g["planned_ns"]<=250000000,"GET timing")
        n+=size
        if case:
            with (case/f"get-{i:02d}.csv").open() as fo:
                lines=list(csv.DictReader(fo))
            t=[g["sent_ns"]]+[int(v["end_ns"]) for v in lines if v["event"]=="sink"]
            check(g["max_contiguous_gap_ns"]==max(y-x for x,y in zip(t,t[1:])) and
                  sum(int(v["result"]) for v in lines if v["event"]=="sink")==size and
                  Counter(v["length"] for v in lines if v["event"]=="submit")==Counter(g["read_lengths"]),
                  "GET activity")
    count=len(row["gets"])
    check((count,n) in ((3,48*2**20),(29,29*122880)) and n==row["smb_bytes"]
          and row["smb_max_pause_ns"]==max(g["max_contiguous_gap_ns"] for g in row["gets"]), "work")
    if case:
        phase=read(case/"phases.jsonl")
        check(phase["schedule_met"] and phase["nfs"]["verified"] and phase["nfs_bytes"]==row["nfs_bytes"]
              and phase["smb"]["digest_match"] and phase["worker"]["worker_cpu_ns"]==row["worker_cpu_ns"],
              "private receipt")
    return [row["worker_cpu_ns"],w["minflt"]]


def review(folder,closed=None):
    if closed:
        check(not (closed/"scope.private.json").exists() and read(closed/"cleanup.json")["verified"]
              and not list(closed.glob("case-*/trace.private.json")), "open scope")
    m=read(folder/"manifest.json")
    check(m["fit_allowed"] is False and m["batch_id"].startswith("closure-p1-"), "campaign")
    for name in ("windows.jsonl","tcp.jsonl"):
        check(digest(folder/name)==m["file_hashes"][name], "exchange digest")
    rows=list(map(json.loads,(folder/"windows.jsonl").read_bytes().splitlines()))
    check(0 < len(rows)==m["records"]<=m["planned_windows"], "attempt count")
    result=[]
    for i,row in enumerate(rows,1):
        case=closed/f"case-{i:02d}" if closed else None
        check(row["run_id"]==f"r{i}" and row["session_id"]==m["batch_id"],"identity")
        if case and case.exists():
            prefix=row["run_id"]+"-"
            for name,val in m["source_sha256"].items():
                if name.startswith(prefix):
                    path=name[len(prefix):]
                    check(Path(path).name==path and digest(case/path)==val, "source digest")
        if row["status"]=="interrupted":
            check(row["smb_bytes"] is row["integrity"] is row["smb_verified_bytes"] is None,"stop")
            result.append("interrupted")
            continue
        check(m["native_check"]["verified"] and row["status"]=="success" and row["integrity"] is True
              and row["smb_bytes"]==row["smb_verified_bytes"], "completion")
        values=(diagnostic if row["stage"]=="p1-diag" else fixed)(row,case)
        result.append([row["provider_requested"],row["tx_profile"],*values])
    return dict(batch=m["batch_id"],unstarted=m["planned_windows"]-len(rows),cpu_ns_minflt=result)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder",type=Path)
    parser.add_argument("--closed",type=Path)
    args=parser.parse_args()
    print(json.dumps(review(args.folder,args.closed)))
