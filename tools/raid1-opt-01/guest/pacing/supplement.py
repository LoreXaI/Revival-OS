#!/usr/bin/env python3
"""Independent closeout of observer-only and barrier probes."""
import json
from pathlib import Path
import re
import sys
from statistics import median

from reduce import vector,describe,require,decode,phases
from observer import ORDER
from experiment import base
from extra import PLAN


def sealed(folder,tag,mode,pins,kernel):
    end=json.loads((folder/"end.json").read_text())
    require(end=={n:base.sha(folder/n) for n in ("console","start.json")},"raw changed")
    manifest=json.loads((folder/"start.json").read_text())
    sha={s.split()[1]:s.split()[0] for s in pins.read_text().splitlines()}
    require(manifest["boot"]["kernel"]==kernel and manifest["kit"]["raid1.ko"]==sha[tag+".ko"]
            and manifest["kit"]["note"]==sha[tag+".note"],"composition")
    raw=(folder/"console").read_text()
    for k in ("FINISH rc=0","IDENTITY "+tag,f"VERIFIED {tag} {mode} raid1 2 1.0"):
        require(raw.count(k)==1,k)
    return raw,end,manifest


def session(root):
    for i,tag in enumerate(ORDER):
        mode="abba" if i<2 else "baab"
        folder=root/"observer"/f"{i:02}-{tag}"
        raw,end,manifest=sealed(folder,tag,mode,base.HERE/"modules.sha256",
            "c646275046a2d25ce0dc8ced7fd4b296bf4aec557ccf00db4633c2ddf12ff67e")
        require(manifest["kit"]["A"]==manifest["kit"]["B"],"executable")
        rows=[]
        for item,chunk in zip(mode.upper(),raw.split("ITEM-")[1:],strict=True):
            require(chunk[0]==item,"series")
            lines=[s.strip() for s in chunk.splitlines() if s.strip()][1:]
            require(lines[0]=="BEGIN mixed 130944","dose")
            a,b=(vector(lines[j].replace(" cpu "," "),"EDGE") for j in (1,4))
            delta=[t-s for s,t in zip(a,b)]
            busy=sum(delta[1:4]+delta[6:9])
            ops=0
            for j,label in ((2,"B"),(3,"C")):
                s,t=vector(lines[j],label),vector(lines[j+3],label)
                require(s[8]==t[8]==0 and t[2]-s[2]>=130944,"drain")
                ops+=t[2]-s[2]
            require(ops==278272,"sectors")
            elapsed,reader,worst,overlap,polls=vector(lines[7],"RESULT")
            samples=vector(lines[8],"READER")
            require(len(samples)==64 and sum(samples)==reader and max(samples)==worst and
                    0<reader<elapsed<=delta[0] and overlap==(64 if item=="A" else 1),"reader")
            rows.append(dict(mode=item,reader_ns=reader,total_ns=elapsed,busy=busy,
                             samples=samples,stats_ns=describe(samples)))
        summary={k:{m:median(r["stats_ns"][m] for r in rows if r["mode"]==k)
                    for m in ("p95","total","p95_no_start","sum_top4")} for k in "AB"}
        yield dict(tag=tag,end=end,order=mode,rows=rows,summary=summary,program=manifest["kit"]["A"])


def diagnostics(folder,tag):
    raw,end,manifest=sealed(folder,tag,"pilot",Path(__file__).with_name("probes.sha256"),
        "dd3137a16fbc7e9495ac08db75ed964e6057ff5e9f70579fd1f99e4df039ac05")
    for marker in ("CONSUMERS-PASS","DELIVERY NFS3","DELIVERY SMB311","WRITER-PASS"):
        require(raw.count(marker)==1,marker)
    lines=raw.splitlines()
    counters=[list(map(int,l.split(","))) for l in lines if re.fullmatch(r"\d+(,\d+){11}",l)]
    require(len(counters)==8,"barriers")
    labels=("raises","pending_at_raise","depth_limit","frozen_at_raise","max_depth_cumulative",
            "wall_1024ns","max_1024ns_cumulative","ge_1ms","releases","reads","reads_with_barrier","reads_slow")
    rows=phases(decode(raw),[(*r,0,"/tmp/data/payload",4) for r in PLAN])
    for i,row in enumerate(rows):
        a,b=counters[2*i:2*i+2]
        diff=[(y-x) if j not in (4,6) else y for j,(x,y) in enumerate(zip(a,b))]
        expected=0 if i==0 else 1023
        require(diff[0]==diff[8]==expected and diff[9]>=64 and min(diff)>=0,"barrier ownership")
        row["barrier"]=dict(zip(labels,diff))
    readers={}
    for s in lines:
        if s.startswith("DUAL "):
            typ,t,*d=vector(s,"DUAL")
            require(len(d)==128 and t>=sum(d) and min(d)>0,"dual")
            readers[typ]=dict(elapsed_ns=t,p95_pread_ns=sorted(d)[121],max_pread_ns=max(d))
    require(set(readers)=={0,1},"readers")
    return dict(tag=tag,end=end,barriers=rows,consumers_depth=4 if tag=="REF" else 2,
                dual=readers,module=manifest["kit"]["raid1.ko"])


def reduce_extra(root):
    stamp=base.sha(root/"SUPPLEMENT.md")
    require(stamp==base.sha(Path(__file__).with_name("SUPPLEMENT.md"))==
            "04d8f2cbe0988e61e9e943405d5436a0d8ab6ed302386c07c89b2ec772f601b9","plan")
    audit=[diagnostics(root/"audited"/f"{j:02}-{tag}",tag) for j,tag in enumerate(("REF","C4"))]
    return dict(plan=stamp,observer=list(session(root)),audit=audit)


if __name__=="__main__":
    print(json.dumps(reduce_extra(Path(sys.argv[1])),indent=2,sort_keys=True))
