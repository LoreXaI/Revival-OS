"""Generate compact counterfactual rows. The oracle stage never runs test scenarios."""
from hashlib import sha256
import json
from pathlib import Path
from statistics import mean

from .engine import BASE,GRID
from .measure import execute,qualify
from .workloads import scenarios


def encoded(obj):
    return json.dumps(obj,sort_keys=True,allow_nan=False,separators=(",",":"))


def hashed(file):
    return sha256(Path(file).read_bytes()).hexdigest()


def save(file,value):
    with file.open("x") as f:
        json.dump(value,f,indent=2,sort_keys=True,allow_nan=False)
        f.write("\n")


def key(point):
    return (sum(abs(a-b) for a,b in zip(point,BASE)),point)


def valid(r):
    return not r["reasons"]


def gain(a,b):
    if not valid(a) or not valid(b):
        return None
    return 100*(a["cpu_ns"]-b["cpu_ns"])/a["cpu_ns"]


def sweep(c,mask=50):
    ref=execute(c,mask=mask)
    if not valid(ref):
        raise ValueError(f'C2 control failed on {c["name"]}: {ref}')
    rows=[]
    for point in GRID:
        item=ref if point==BASE else qualify(execute(c,point,mask=mask),ref)
        rows.append(item)
    return dict(case=c,profile=execute(c,prefix=True,mask=mask),arms=rows)


ORIGINAL=GRID.index(BASE)


def fixed(group):
    eligible=[i for i in range(len(GRID)) if all(valid(r["arms"][i]) for r in group)]
    if not eligible:
        raise ValueError("no common profile")
    def score(i):
        return (sum(r["arms"][i]["cpu_ns"]/r["arms"][ORIGINAL]["cpu_ns"] for r in group),key(GRID[i]))
    return min(eligible,key=score)


def best(row):
    return min((i for i,a in enumerate(row["arms"]) if valid(a)),
               key=lambda i:(row["arms"][i]["cpu_ns"],key(GRID[i])))


def bounds(group,static):
    cases=[]
    for r in group:
        arms=r["arms"]
        ref,st,ideal=arms[ORIGINAL],arms[static],arms[best(r)]
        cases.append(dict(name=r["case"]["name"],valid=sum(map(valid,arms)),
                          optimum=GRID[best(r)],static_invalid=st["reasons"],
                          optimum_ties=sum(valid(x) and x["cpu_ns"]==ideal["cpu_ns"] for x in arms),
                          static_gain=gain(ref,st),oracle_vs_static=gain(st,ideal),
                          oracle_vs_c2=gain(ref,ideal)))
    report=dict(cases=cases)
    for k in ("static_gain","oracle_vs_static","oracle_vs_c2"):
        values=[c[k] for c in cases if c[k] is not None]
        report[k]=dict(n=len(values),mean_pct=mean(values) if values else None,
                       max_pct=max(values,default=None))
    return report


def matrix(data,split,out):
    result=[]
    with (out/(split+".jsonl")).open("x") as f:
        for case in data:
            if case["split"]!=split:
                continue
            row=sweep(case)
            print(encoded(row),file=f)
            result.append(row)
    if not result:
        raise ValueError("empty split")
    return result


def oracle(production,out):
    out.mkdir(parents=True,exist_ok=False)
    data=scenarios(production)
    groups={s:matrix(data,s,out) for s in ("train","validation")}
    idx=fixed(groups["train"])
    result=dict(fixed=GRID[idx],arms=len(GRID),input_sha256=hashed(production),
                input_plan_sha256=sha256(encoded(data).encode()).hexdigest(),
                inputs={s:hashed(out/(s+".jsonl")) for s in groups},
                **{s:bounds(g,idx) for s,g in groups.items()})
    result["expand"]=all(v["oracle_vs_static"]["mean_pct"] is not None
                         and v["oracle_vs_static"]["mean_pct"]>1 and
                         v["static_gain"]["n"]==len(v["cases"]) for v in (result["train"],result["validation"]))
    save(out/"oracle.json",result)


if __name__=="__main__":
    import argparse
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("production",type=Path)
    cli.add_argument("out",type=Path)
    args=cli.parse_args()
    oracle(args.production,args.out)
