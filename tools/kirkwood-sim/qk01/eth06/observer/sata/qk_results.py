# SPDX-License-Identifier: GPL-3.0-or-later
"""QK-01 ARM926 UP synthetic SCSI reads. No physical inputs or rate fitting."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re

LABELS = ("io00a","io00b","io10a","io10b","io20a","io20b","io21a")
STEPS = ("base","other","inquiry","first","second","raid")
READS = {"other":256,"first":16,"second":16,"raid":16}
FIELDS = ("bio","md_bio","issue","foreign","ignored","complete","errors",
          "delivered0","delivered1","detached","lag0_ns","lag1_ns")
CLOCKS = ("wall_ns","process_cpu_ns")
INPUTS = {
    "extras":"060a49f471071bc06b1dae22862dd1d593a6b92c946ff988cab33ae3e1aac517",
    "module":"3c4a35c2fb2892a7fcccd184e126353a141a8bb6924064511f4e7e2a42a52ce3",
    "reader":"9fcf0affcd3b15595f8fdefd434c8908c80517ea9ab6b47b3c4fdb47f8f22217"
}
INIT = {
    "00":"70948d73c76831c795cb92df14e5e9736b19b6cde595637684ea6d1addb7c228",
    "10":"a767b1cbd093cc20da7e5d13f4825a7bfc7b338a393e2beadc436e4b70c5345d",
    "20":"6856fee5728589ae7bd49dbad0dd685d2b9b69ce66a4150c6559bd5a2530cad8",
    "21":"3f6d0c086300d4cfd891476037b63584ccf09b5adf7408630d6141687a1ee0f1"
}


def require(ok, label):
    if not ok:
        raise ValueError(label)


def digest(data):
    return sha256(data).hexdigest()


def boot(console):
    text=console.decode("ascii").replace("\r","")
    require(not any(k in text for k in ("QK_ERR","Kernel panic","Oops:","BUG:","WARNING:",
                                          "Call trace:","I/O error","failed to load")), "abnormal boot")
    marks=("Linux version 6.12.119 ","CPU: ARM926EJ-S ","Machine model: ARM Versatile PB",
           "Run /qk-init as init process","md/raid1:md0: active with 2 out of 2 mirrors",
           "mdadm: array /dev/md0 started.","qk_first: loading out-of-tree module taints kernel.",
           "\nQK_IDLE_DONE\n","reboot: Restarting system")
    require(all(text.count(m)==1 for m in marks) and
            [text.index(m) for m in marks]==sorted(text.index(m) for m in marks),"boot markers")
    for idx,name in enumerate("abcd"):
        require(text.count(f"sd 0:0:{idx}:0: [sd{name}] Attached SCSI disk")==1, "disks")
    require(text.count("Direct-Access     QEMU     QEMU HARDDISK")==4,"synthetic SCSI")


def extract(work):
    out={}
    for label in LABELS:
        case=Path(work)/label
        source=Path(work)/("input-"+label)
        pins=json.loads((source/"pins.json").read_text())
        expected=(INIT[label[2:4]],INPUTS["extras"],INPUTS["module"],INPUTS["reader"])
        for i,name in enumerate(("/qk-init","/qk-extras","/qk_first.ko","/qk_io")):
            require(digest((source/f"file{i}").read_bytes())==pins[name]==expected[i],"overlay "+label)
        console=(case/"console").read_bytes()
        boot(console)
        events=(case/"events").read_bytes()
        out[label]=dict(console_sha256=digest(console),events_sha256=digest(events),
                        init_sha256=expected[0],events=events.decode("ascii"))
    return dict(schema="sata02-qk-reads-v1",shared=INPUTS,cases=out)


def parse(text):
    lines=text.splitlines()
    require(text=="\n".join(lines)+"\n" and len(lines)==10,"framing")
    snapshots={}
    times={}
    def values(prefix,n):
        match=re.fullmatch(prefix+" (0|[1-9][0-9]{0,18})"*n,lines.pop(0))
        require(match,"record "+prefix)
        return tuple(map(int,match.groups()))
    for step in STEPS:
        snapshots[step]=dict(zip(FIELDS,values(step,len(FIELDS))))
        if step in READS:
            pair=values("time "+step,len(CLOCKS))
            require(all(0<x<2**63 for x in pair),"clock "+step)
            times[step]=dict(zip(CLOCKS,pair))
    times["total"]={k:sum(times[i][k] for i in READS) for k in CLOCKS}
    return snapshots,times


def reduce_case(label, text):
    mode,stale=map(int,label[2:4])
    snapshots,times=parse(text)
    prior=dict.fromkeys(FIELDS,0)
    deltas={}
    for step in STEPS:
        row=snapshots[step]
        delta={k:row[k]-prior[k] for k in FIELDS}
        require(min(delta.values())>=0 and not row["errors"],"reset or error "+step)
        require(max(row[k] for k in FIELDS[:10])<2**31,"counter range")
        require(all(not prior[k] or not delta[k] for k in FIELDS[-2:]), "lag overwritten")
        if not mode:
            require(not any(row.values()),"inert control")
        elif step in ("base","other"):
            require(row["issue"]==row["foreign"] and not row["ignored"],"foreign classification")
            if step=="other":
                require(delta["foreign"]>=READS["other"],"uncovered other traffic")
        else:
            require(not delta["foreign"],"unexpected foreign event")
            issued,ignored=delta["issue"],delta["ignored"]
            if step=="inquiry":
                require((issued,ignored)==(1,1),"INQUIRY")
            if step=="first":
                require((issued,ignored)==(16,16*stale),"first member")
            if step=="second":
                require(not ignored and (issued==16 if stale else 1<=issued<=16),"second member")
            if step=="raid":
                require((issued==16 and ignored<=16) if stale else issued==ignored==0,"post-delivery")
        both=step in ("second","raid")
        d0=int(bool(mode) and not stale and (step=="first" or both))
        d1=int(bool(mode) and both)
        require([row[k] for k in FIELDS[7:10]]==[d0,d1,d0*d1],"delivery/detachment")
        require([int(row[k]>0) for k in FIELDS[-2:]]==[d0,d1],"lag without delivery")
        if mode==2:
            # Workload-specific invariants for the fixed 4 KiB QK reads.
            # A request completion need not represent a full request in general.
            n=delta["foreign"] if step in ("base","other") else READS.get(step,0)
            md=16 if step=="raid" else 0
            require((delta["bio"],delta["md_bio"],delta["complete"])==
                    (n+md,md,n+int(step=="inquiry")), "block coverage "+step)
        else:
            require(not (row["bio"] or row["md_bio"] or row["complete"]),"inactive probe")
        deltas[step]={k:delta[k] for k in FIELDS[:6]}
        prior=row
    return dict(mode=mode,stale=bool(stale),loops=times,callback_deltas=deltas,
                at_last_snapshot=prior,foreign_before_base=snapshots["base"]["foreign"] if mode else None,
                excess_foreign_in_other=deltas["other"]["foreign"]-READS["other"] if mode else None)


def report(evidence):
    require(evidence["schema"]=="sata02-qk-reads-v1" and evidence["shared"]==INPUTS,"profile")
    raw=evidence["cases"]
    require(set(raw)==set(LABELS),"cohort")
    seen=set()
    out={}
    for label in LABELS:
        r=raw[label]
        require(r["init_sha256"]==INIT[label[2:4]],"profile "+label)
        require(digest(r["events"].encode("ascii"))==r["events_sha256"],"events integrity")
        for key in ("console_sha256","events_sha256"):
            sha=r[key]
            require(re.fullmatch("[0-9a-f]{64}",sha) and sha not in seen,"duplicate boot")
            seen.add(sha)
        out[label]=reduce_case(label,r["events"])
    def values(mode,stage,k):
        return [out[f"io{mode}0{i}"]["loops"][stage][k] for i in "ab"]
    # No randomized pairing and no price per callback. Span is max-min.
    spans={str(m):{s:{k:max(values(m,s,k))-min(values(m,s,k)) for k in CLOCKS}
           for s in (*READS,"total")} for m in range(3)}
    contrasts={}
    for left,right in ((1,0),(2,0),(2,1)):
        def gap(stage,k):
            a,b=values(left,stage,k),values(right,stage,k)
            return [min(a)-max(b),max(a)-min(b)]
        contrasts[f"{left}_minus_{right}"]={s:{k:gap(s,k) for k in CLOCKS} for s in (*READS,"total")}
    return dict(schema="sata02-qk-summary-v1",scope="ARM926 UP synthetic SCSI, timed pread loops only",
                fit_allowed=False,read_bytes=4096,reads=READS,cases=out,replicate_span_ns=spans,
                all_cross_deltas_ns=contrasts)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    source=parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--extract",type=Path)
    source.add_argument("--replay",type=Path)
    args=parser.parse_args()
    if args.extract:
        result=extract(args.extract)
        report(result)
    else:
        result=report(json.loads(args.replay.read_text()))
    print(json.dumps(result,indent=2,sort_keys=True))
