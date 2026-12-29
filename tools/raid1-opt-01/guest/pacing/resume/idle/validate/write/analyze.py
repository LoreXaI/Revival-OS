"""Disk deltas and matched job clocks, no attribution to individual BIOs."""
from pathlib import Path
import sys
import json
from itertools import accumulate
from collections import Counter
from hashlib import sha256
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from report import require, vector, base, ORDERS, p95, DOSE, V6

HERE = Path(__file__).resolve().parent
V8 = V6.parent.parent/"v8/samples.json"


def cell(lines,post,kind,fresh):
    i = lines.index(f"CELL {post} {kind}")+1
    def diff(offset,label):
        def read(j):
            return vector(lines[j].replace(" cpu "," "),label)
        a,b = read(i+offset), read(i+offset+3)
        require(len(a)==len(b)==(11 if not offset else 17),"length")
        return [v-u for u,v in zip(a,b)]
    cpu = diff(0,"EDGE")
    disks = [diff(1,"B"),diff(2,"C")]
    k,wall = vector(lines[i+6],"MIX")
    require(kind==k and 0<wall<=cpu[0] and min(cpu)>=0,"wall")
    jobs = []
    for j in (0,1):
        idx,overlap,end,*intervals = vector(lines[i+7+j],"JOB")
        require(j==idx and len(intervals)==64 and min(intervals)>0 and overlap==64 and
                sum(intervals)<=end<=wall,"job")
        jobs.append(dict(overlap=overlap,duration_ns=end,intervals_ns=intervals))
    counts = vector(lines[i+9],"COUNT") if fresh else None
    return dict(post=post,kind=kind,wall_ns=wall,jobs=jobs,counts=counts,disks=disks,
                busy=sum(cpu[1:4]+cpu[6:9]))


def boot(root,order,fresh):
    name = "writers" if fresh else "mix"
    folder = root/name/(order+"C4")
    seal = json.loads((folder/"end.json").read_text())
    require(seal=={f:base.sha(folder/f) for f in ("start.json","console")},"receipts")
    m = json.loads((folder/"start.json").read_text())
    archive = json.loads(V8.read_text())
    old, = [b for b in archive["boots"] if b["order"]==order and b["series"]=="mix"]
    if not fresh:
        require(seal==old["receipts"],"prior console")
    else:
        pin = (HERE/"filter.sha256").read_text().splitlines()[-1].split()[0]
        pins = {s.split()[1]:s.split()[0] for s in (base.HERE/"modules.sha256").read_text().splitlines()}
        require(m["boot"]["kernel"]==pin and m["mode"]==order and m["tag"]=="C4" and
                m["kit"]["raid1.ko"]==pins["C4.ko"] and m["kit"]["note"]==pins["C4.note"] and
                m["kit"]["mix"]=="5e0f4cf3057dd1491e9ed4b6708a3b67447d2cd0ebf59b77e2de4ffd07021914","pins")
    raw = (folder/"console").read_text()
    for marker in ("FINISH rc=0","IDENTITY C4",f"VERIFIED C4 {order} raid1 2 1.0",
                   "MIXPASS","WRITER-PASS","[mq-deadline]"):
        require(raw.count(marker)==1,marker)
    lines = [l.strip() for l in raw.splitlines() if l.strip()]
    design = [(p,k) for p in (0,4,19) for k in (2,3,5,6,7)] if fresh else [
              (p,k) for p in (0,4) for k in (2,3)]
    if order=="return":
        design.reverse()
    if fresh:
        expected = "".join(f"{p} {k}\n" for p,k in design)
        require(m["kit"]["phases"]==sha256(expected.encode()).hexdigest(),"matrix")
        require([tuple(vector(l,"CELL")) for l in lines if l.startswith("CELL ")]==design,"order")
    rows = [cell(lines,p,k,fresh) for p,k in design]
    if not fresh:
        for r in rows:
            x, = [x for x in old["rows"] if (x["kind"],x["post"])==(r["kind"],r["post"])]
            require(x["jobs"]==r["jobs"] and x["busy"]==r["busy"] and x["wall_ms"]==r["wall_ns"]/1e6,
                    "archive")
    return dict(order=order,name=name,receipts=seal,kernel=m["boot"]["kernel"],rows=rows)


def reduce_cell(r):
    a,b = r["jobs"]
    writing = r["kind"]!=2
    sync = 64 if r["kind"]>=6 else 8
    for j in (a,b):
        require(len(j["intervals_ns"])==64 and 0<sum(j["intervals_ns"])<=j["duration_ns"]<=r["wall_ns"],"job")
    pair = max(a["duration_ns"],b["duration_ns"])
    disk = [sum(v) for v in zip(*r["disks"],strict=True)]
    require(len(disk)==17 and disk[2]>=DOSE*2+(1 if writing else 2)*16384,"read")
    if writing:
        require(min(d[6] for d in r["disks"])>=16384, "replication")
    if r["counts"] is not None:
        drains,yields,rd,wr = r["counts"]
        require(0<=max(yields,rd,wr)<=drains and (r["post"] or not yields) and
                (r["post"]!=19 or yields<=rd),"filter")
    def ends(j):
        return list(accumulate(j["intervals_ns"],initial=j["duration_ns"]-sum(j["intervals_ns"])))
    at,bt=ends(a),ends(b)
    common,i,j=max((max(0,min(ax,bx)-max(ay,by)),i,j)
        for i,(ay,ax) in enumerate(zip(at,at[1:]),1)
        for j,(by,bx) in enumerate(zip(bt,bt[1:]),1))
    t = b["intervals_ns"]
    return dict(common_max_ms=common/1e6,read_i=i,second_i=j,second_sync=writing and j%sync==0,
                kind=r["kind"],post=r["post"],counts=r["counts"],useful=16000000000/pair,
                bundle=16000000000/r["wall_ns"],both_ms=pair/1e6,
                total_ms=r["wall_ns"]/1e6,residual_ms=(r["wall_ns"]-pair)/1e6,
                job_ms=[j["duration_ns"]/1e6 for j in (a,b)],
                p95_ms=[p95(j["intervals_ns"])/1e6 for j in (a,b)],
                max_ms=[max(j["intervals_ns"])/1e6 for j in (a,b)],
                second_start_ms=(b["duration_ns"]-sum(t))/1e6,
                with_fsync_ms=sum(t[sync-1::sync])/1e6 if writing else None,
                without_fsync_ms=(sum(t)-sum(t[sync-1::sync]))/1e6 if writing else None,
                reads=disk[0],merges=disk[1],read_sectors=disk[2],read_ms=disk[3],
                writes=disk[4],write_sectors=disk[6],write_ms=disk[7],flush=disk[15],
                flush_ms=disk[16],busy=r["busy"],cpu_ms_MiB=10*r["busy"]/16)


def replay(data):
    require(data["v8"]==base.sha(V8),"source")
    out={}
    for b in data["boots"]:
        group=out.setdefault(b["name"],{})
        base_rows = {r["kind"]:reduce_cell(r) for r in b["rows"] if not r["post"]}
        for r in b["rows"]:
            x=reduce_cell(r)
            ref=base_rows[r["kind"]]
            x["delta_pct"]={key:100*(x[key]/ref[key]-1) for key in ("useful","bundle","busy")}
            group.setdefault(str(r["kind"]),{}).setdefault(str(r["post"]),{})[b["order"]]=x
    old=json.loads(V6.read_text())
    out["poll_v6"]={}
    for b in old["series"]["ramp"]:
        if b["tag"]!="C4":
            continue
        row, = [r for r in b["rows"] if r["post"]==4 and r["probe"] and r["policy"]=="native"]
        cuts=[dict(zip(old["columns"],x)) for x in row["events"]]
        out["poll_v6"][b["mode"]]=Counter(str(q["poll"]) for q in cuts if q["during"])
    return out


if __name__=="__main__":
    action,path=sys.argv[1:]
    require(action in ("collect","replay"),"action")
    x=(dict(v8=base.sha(V8),boots=[boot(Path(path),o,f) for f in (False,True) for o in ORDERS])
       if action=="collect" else replay(json.loads(Path(path).read_text())))
    print(json.dumps(x,indent=1,sort_keys=True))
