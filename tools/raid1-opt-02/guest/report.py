"""Reduce sealed private runs and replay the publishable counters separately."""
import argparse
import json
from pathlib import Path
import launch as l
from launch import check, sha, HERE, prev
from audit import KEYS

GROUPS = ("functional","fault0","fault1","compat","writer","services","direct","audit","perf")
PLAN = "d9685ed900812f9be074af9546c9158c1a7cf2c2bf2f268e9409f7f9701dac85"
MEASURE = ("BEGIN ", "EDGE ", "B ", "C ", "RESULT ", "READER ")


def cases(group):
    return l.matrix("writer" if group=="direct" else group)


def audit(lines):
    order = ["normal","load","refuse","partial","repair","after","repeat"]
    check(lines.count("AUDIT-PASS")==1 and "/tmp/load/block: OK" in lines, "audit end")
    rows = {}
    memory = {}
    for line in lines:
        if line.startswith("AVAIL "):
            _,name,value=line.split()
            memory[name]=int(value)
        if line.startswith("BOOK "):
            _,name,fields=line.split()
            row=dict(zip(KEYS,map(int,fields.split(",")),strict=True))
            check(name==order[len(rows)] and row["private"]==row["closed"]==1, "order")
            if rows:
                check(row["cycle"]==list(rows.values())[-1]["cycle"]+1, "lost cycle")
            check(row["refbad"]==row["got"]==0 and row["put"]==row["pages"]
                  and row["built"]==row["destroyed"] and row["taken"]==row["returned"]==1023,
                  "unbalanced")
            check(row["fault"]==int(name in ("refuse","partial")), "fault")
            check(row["attempts"]==row["built"]+(name=="partial")
                  and row["pages"]==64*row["built"]+5*(name=="partial"), "allocation")
            if name in ("refuse","repair"):
                check(row["initial"]==32 and row["fast"]==0 and row["built"]>=32, "native")
            else:
                check(32<=row["floor"]<row["initial"],"reserve")
                if name=="partial":
                    check(row["initial"]==36 and 0<row["fast"]<1023,"partial")
                else:
                    check(row["initial"]==row["built"]==64 and row["fast"]==1023,"reuse")
            rows[name]=row
    check(list(rows)==order and memory["during"]<min(memory["before"],memory["after"]),"load")
    return dict(cycles=rows,available_KiB=memory)


def acquire(root):
    check(sha(root/"freeze")==PLAN, "freeze")
    for line in (root/"freeze").read_text().splitlines():
        h,name=line.split()
        check(sha(HERE/name)==h, "changed program")
    all_groups={}
    for group in GROUPS:
        if group=="audit":
            l.PINS.update({k:h for h,k in (r.split() for r in (HERE/"audit.sha256").read_text().splitlines())})
        rows=[]
        for j,(tag,mode,case) in enumerate(cases(group)):
            d=root/"runs"/group/f"{j:02}-{tag}"
            r=l.validate(d,tag,mode,case)
            kit=json.loads((d/"start.json").read_text())["kit"]
            lines=[s.strip() for s in (d/"console").read_text().splitlines() if s.strip()]
            r["scripts"]={k:v for k,v in kit.items() if k.endswith(".sh")}
            if group=="direct":
                check(kit["direct"]==(HERE/"direct.sha256").read_text().split()[0]
                      and lines.count("DIRECT-8-MiB")==1, "direct writer")
            if group=="audit":
                r["trace"]=[s for s in lines if s.startswith(("BOOK ","AVAIL ","AUDIT-PASS","/tmp/load/block: OK"))]
                audit(r["trace"])
            if group=="perf":
                r["trace"]=[s for s in lines if s.startswith(MEASURE)]
                check(prev.perf(r["trace"])==r.pop("metrics"), "excerpt")
            rows.append(r)
        all_groups[group]=rows
    return dict(freeze_sha256=PLAN,groups=all_groups)


def phases(lines):
    out=prev.perf(lines)
    starts=[i for i,s in enumerate(lines) if s.startswith("BEGIN ")]
    for i,phase in zip(starts,prev.PHASES,strict=True):
        item=out[phase]
        item["members"]=[]
        for k in (i+2,i+3):
            start,end=[prev.numbers(lines[j][1:]) for j in (k,k+3)]
            d=[b-a for a,b in zip(start,end,strict=True)]
            item["members"].append(dict(reads=d[0],merges=d[1],sectors=d[2],
                                        KiB_per_read=d[2]/(2*d[0]),
                                        weighted_ms=d[10],depth=d[10]/item["edge_ms"]))
    durations=prev.numbers(lines[starts[-1]+8][7:])
    out["mixed"].update(over16=sum(t>16000000 for t in durations),
                        over100=sum(t>100000000 for t in durations),
                        reader_MiB_s=8000/out["mixed"]["reader_ms"])
    return out


def reduce(data):
    check(data["freeze_sha256"]==PLAN, "plan")
    groups=data["groups"]
    check(set(groups)==set(GROUPS), "groups")
    seen=set()
    for g,rows in groups.items():
        for r,(tag,mode,case) in zip(rows,cases(g),strict=True):
            check((r["tag"],r["mode"],tuple(r["case"]))==(tag,mode,case), "profile order")
            check(r["boot"]["kernel"]==l.PINS[l.parts(tag)[0]], "kernel")
            h=r["pins"]["console"]
            check(h not in seen, "duplicate console")
            seen.add(h)
            if g.startswith("fault"):
                check(r["mismatch_sectors"]>0 and not r["mismatch_sectors"]%128, "fault")
    tests=[phases(r["trace"]) for r in groups["perf"]]
    contrasts=[]
    n=len(l.PROFILES)
    for order,slots in enumerate((tests[:n],tests[n:][::-1]),1):
        m=dict(zip(l.PROFILES,slots,strict=True))
        for test,ref in (("C4","REF"),("LDMIA","REF"),("LDMIA","C4"),
                         ("C4-R","C4"),("LDMIA-R","LDMIA"),("LDMIA-U","LDMIA"),
                         ("LDMIA-R-U","LDMIA-R"),("LDMIA-R-U","LDMIA-U")):
            for phase in prev.PHASES:
                a,b=m[test][phase],m[ref][phase]
                keys=["ms","logical_MiB_s","cpu_ms_MiB"]
                if phase=="mixed":
                    keys+=["reader_p95_ms","reader_max_ms","reader_MiB_s"]
                delta={k:100*(a[k]/b[k]-1) for k in keys}
                contrasts.append(dict(order=order,test=test,ref=ref,phase=phase,
                                      comparable3=abs(delta["logical_MiB_s"])<=3,
                                      delta_pct=delta))
    return dict(boots=len(seen),counts={k:len(v) for k,v in groups.items()},
                audit=audit(groups["audit"][0]["trace"]),phases=tests,contrasts=contrasts)


def render(obj):
    return json.dumps(obj,sort_keys=True,allow_nan=False,indent=2)+"\n"


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("public",type=Path)
    p.add_argument("--archive",type=Path)
    args=p.parse_args()
    folder=args.public
    if args.archive:
        source=acquire(args.archive)
        report=reduce(source)
        folder.mkdir(exist_ok=False)
        (folder/"samples.json").write_text(render(source))
        (folder/"report.json").write_text(render(report))
        (folder/"SHA256SUMS.txt").write_text("".join(
            f"{sha(f)}  {f.name}\n" for f in sorted(folder.glob("*.json"))))
    inventory = "guest.sha256.txt" if (folder/"guest.sha256.txt").exists() else "SHA256SUMS.txt"
    check((folder/inventory).read_text()=="".join(
        f"{sha(folder/name)}  {name}\n" for name in ("report.json","samples.json")), "hashes")
    data=json.loads((folder/"samples.json").read_text())
    out=reduce(data)
    check(render(out)==(folder/"report.json").read_text(),"replay")
    print(out["boots"],out["counts"])
