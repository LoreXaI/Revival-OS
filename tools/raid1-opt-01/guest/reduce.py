#!/usr/bin/env python3
"""Replay guest admissions, accounting, service and RC01 receipts. No measurements."""
import base64
import json
from pathlib import Path
import re
import runpy
import sys

from run import CASES, HERE, TAGS, check, sha

DEFAULT = CASES[1]
PINS = {s.split()[1]:s.split()[0] for s in (HERE/"modules.sha256").read_text().splitlines()}
PHASES = ("free", "repair", "limited", "mixed")


def matrix():
    yield "functions","functional",[(t,DEFAULT) for t in TAGS]
    yield "orders","perf",[(t,DEFAULT) for t in TAGS+TAGS[::-1]]
    yield "twelve","compat",[("REF",case) for case in CASES]
    yield "multi","compat",[(t,c) for t in ("C4","LDMIA") for c in CASES
                             if c[0]=="raid1" and c[1] in (3,4)]
    yield "observation","diag",[("DIAG",DEFAULT)]
    for name,mode in (("svc2","services"),("writes","writer"),("left","fault0"),("last","fault1")):
        yield name,mode,[(t,DEFAULT) for t in TAGS]


def numbers(s):
    return [int(n) for n in s.split()]


def perf(lines):
    chunks=[j for j,s in enumerate(lines) if s.startswith("BEGIN ")]
    check(len(chunks)==4,"phase count")
    result={}
    for phase,op,j in zip(PHASES,("check","repair","check","mixed"),chunks):
        check(lines[j]==f"BEGIN {op} 130944","dose/order")
        def edge(i):
            edge,b,c=lines[i:i+3]
            check(edge.startswith("EDGE ") and b.startswith("B ") and c.startswith("C "),"edges")
            return [numbers(edge.replace("cpu","").split(" ",1)[1]),numbers(b[1:]),numbers(c[1:])]
        start,end=edge(j+1),edge(j+4)
        cpu,*devices=[[y-x for x,y in zip(a,b,strict=True)] for a,b in zip(start,end)]
        edge_ns=cpu.pop(0)
        check(len(cpu)==10 and min(cpu)>=0,"tick regression")
        ticks=sum(cpu[:8])-cpu[3]-cpu[4]
        check(ticks>0,"CPU")
        for a,b in zip(start[1:],end[1:]):
            check(a[8]==b[8]==0,"undrained")
        reads=[d[2] for d in devices]
        mixed=phase=="mixed"
        check(min(reads)>=130944 and sum(reads)==2*130944+16384*mixed,"member sectors")
        check(lines[j+7].startswith("RESULT "),"result")
        elapsed,reader,longest,overlap,polls=numbers(lines[j+7][7:])
        check(0<elapsed<=edge_ns and polls>0,"clock")
        info=dict(ms=elapsed/1e6,edge_ms=edge_ns/1e6,cpu=cpu,ticks=ticks,
                  busy_pct=100*ticks/sum(cpu[:8]),cpu_ms_MiB=ticks*10/(130944/2048),
                  logical_MiB_s=(130944/2048)*1e9/elapsed,polls=polls,
                  sectors=reads,operations=[d[0] for d in devices],
                  sectors_written=[d[6] for d in devices])
        if mixed:
            check(lines[j+8].startswith("READER "),"reader")
            samples=numbers(lines[j+8][7:])
            check(len(samples)==64 and min(samples)>0 and sum(samples)==reader
                  and max(samples)==longest and 0<overlap<=64,"concurrent payload")
            info.update(reader_ms=reader/1e6,reader_max_ms=longest/1e6,
                        reader_p95_ms=sorted(samples)[60]/1e6,overlap=overlap)
        else:
            check(reader==longest==overlap==0,"unexpected work")
        result[phase]=info
    return result


def compare(runs):
    pairs=[]
    for order,row in enumerate((runs[:4],runs[4:][::-1])):
        for tag,test in zip(TAGS[1:],row[1:],strict=True):
            for phase in PHASES:
                ref,t=row[0][phase],test[phase]
                rate=t["logical_MiB_s"]/ref["logical_MiB_s"]
                entry=dict(order=order+1,tag=tag,phase=phase,within5=abs(rate-1)<=.05,
                           cpu_saved_pct=100*(1-t["ticks"]/ref["ticks"]),
                           speed_delta_pct=100*(rate-1))
                if phase=="mixed":
                    entry.update(reader_delta_pct=100*(t["reader_ms"]/ref["reader_ms"]-1))
                pairs.append(entry)
    return pairs


def observation(lines):
    decode=runpy.run_path(str(HERE.parent/"diag/decode.py"))["decode"]
    result=[]
    for n in (2,1):
        a,b=[lines.index(f"RC01-{n}-{edge}") for edge in ("start","end")]
        report=decode(base64.b64decode("".join(lines[a+1:b]),validate=True))
        check(report["mode"]=={1:"comparison",2:"bracket"}[n] and report["complete"] and report["undisturbed_by_switch_counter"],"RC01")
        result.append({k:report[k] for k in ("sha256","mode","totals","elapsed_ms_per_mib")})
    return result


def receipt(folder,mode,tag,case):
    pins=json.loads((folder/"end.json").read_text())
    check(pins=={s:sha(folder/s) for s in ("console","start.json")},"raw changed")
    start=json.loads((folder/"start.json").read_text())
    check((start["tag"],start["mode"],tuple(start["case"]))==(tag,mode,case),"manifest")
    kit=start["kit"]
    check(kit["payload"]=="13075fc05c7ca998f5bae152157908855ed28ce2ad29928af69e78b57ed02f38","pattern")
    check(kit["measure"]=="335a4622c505444fa2db3450c6096606bab208fd6f47d8981c4000dd35e47ec8","reader")
    lines=[line.strip() for line in (folder/"console").read_text().splitlines() if line.strip()]
    summary=dict(mode=mode,tag=tag,case=case,pins=pins,runner=start["runner"],shell=kit["guest.sh"])
    def require(line):
        check(lines.count(line)==1,str(folder.name)+" "+line)
    require("VERIFIED "+" ".join(map(str,(tag,mode,*case))))
    require("FINISH rc=0")
    check(lines.count("payload: OK")>=4 and "Pass 5: Checking group summary information" in lines,"integrity")
    if case[0]=="raid1":
        check(kit["raid1.ko"]==PINS[tag+".ko"] and kit["note"]==PINS[tag+".note"],"module")
        for line in ("IDENTITY "+tag,"NEGATIVE-SHA","NEGATIVE-ABI"):
            require(line)
        if mode=="compat":
            require("NEGATIVE-MISSING")
            require("MODPROBE-LOADED")
    if mode=="functional":
        for line in ("MISMATCH check 512","MISMATCH repair 512","CANCEL-RESUMED",
                     "FUNCTIONAL-PASS","RECOVERY-VERIFIED"):
            require(line)
    if mode=="writer":
        require("WRITER-PASS")
    if mode=="services":
        require("DELIVERY SMB311")
        require("DELIVERY NFS3")
        edges=[int(s.split()[0]) for s in lines if re.fullmatch(r"\d+ / 130944",s)]
        check(len(edges)==4 and all(0<=a<=b<130944 for a,b in zip(edges[::2],edges[1::2])),"overlap")
        summary.update(service_sectors=edges)
    if mode.startswith("fault"):
        side,sector=("sdb",34816) if mode=="fault0" else ("sdc",132864)
        require("FAULT-EIO")
        require("FAULT-CLEAN "+side)
        check(any(f"I/O error, dev {side}, sector {sector} " in s and "(READ)" in s for s in lines),"fault")
        counts=[int(s.split()[1]) for s in lines if s.startswith("FAULT-MISMATCH ")]
        check(len(counts)==1 and counts[0]>0 and counts[0]%128==0,"recovery accounting")
        summary.update(mismatch_sectors=counts[0],member=side,sector=sector)
    if mode=="diag":
        summary["rc01"]=observation(lines)
    if mode=="perf":
        summary["metrics"]=perf(lines)
    return start["boot"],summary


def reduce(work):
    forecast=sha(HERE/"FORECAST.md")
    check(forecast==sha(work/"FORECAST.md")=="898cae5cefd3b6d4afd7ffb9ca0851be3279d919d3473268cb97f4ba69ee8058","plan")
    groups={}
    machine=None
    for name,mode,series in matrix():
        groups[name]=[]
        for j,(tag,case) in enumerate(series):
            boot,info=receipt(work/name/f"{j:02}-{tag}",mode,tag,case)
            if machine is None:
                machine=boot
            check(boot==machine and boot["kernel"]=="c646275046a2d25ce0dc8ced7fd4b296bf4aec557ccf00db4633c2ddf12ff67e","boot")
            groups[name].append(info)
    return dict(plan=forecast,boot=machine,modules=PINS,groups=groups,
                pairs=compare([o["metrics"] for o in groups["orders"]]))


if __name__=="__main__":
    print(json.dumps(reduce(Path(sys.argv[1])),indent=2,sort_keys=True))
