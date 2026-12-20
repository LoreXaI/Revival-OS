"""Closed-loop replay after locking the diagnostic tree and the two manual rules."""
import argparse
from collections import Counter
import csv
import json
from pathlib import Path
from statistics import mean
from hashlib import sha256
from .choose import choose
from .engine import GRID
from .measure import execute,qualify
from .online import Selector
from .scan import ORIGINAL, best, bounds, encoded, gain, hashed, key, matrix, save, valid
from .workloads import scenarios

HERE=Path(__file__).parent


def inputs():
    return {f.name:hashed(f) for f in sorted(HERE.glob("*.py")) if not f.name.startswith("test_")}


def lock(data):
    for name in ("oracle.json","tree.json"):
        if hashed(data/name)!=hashed(HERE/"results"/name):
            raise ValueError("unapproved tree or oracle")
    return dict(code=inputs(),tree=hashed(data/"tree.json"),oracle=hashed(data/"oracle.json"))


def compare(row,tree,static,mask):
    c=row["case"]
    ref=execute(c,mask=mask)
    action,reason=choose(tree,row["profile"])
    if mask==50 and encoded(ref)!=encoded(row["arms"][ORIGINAL]):
        raise ValueError("C2 replay changed")
    methods={}
    for name,i in (("current",ORIGINAL),("fixed",static),("tree",action),("oracle",best(row))):
        if mask!=50 and name=="oracle":
            continue
        x=row["arms"][i] if mask==50 else qualify(execute(c,GRID[i],mask=mask),ref)
        methods[name]=(x,"/".join(map(str,GRID[i])))
    for mode in ("window","callback"):
        methods[mode]=(qualify(execute(c,selector=Selector(mode),mask=mask),ref),"online")
    for stage in ("r4","c1"):
        methods[stage]=(qualify(execute(c,stage=stage,mask=mask),ref),"historical")
    for name,(result,point) in methods.items():
        yield dict(split=c["split"],case=c["name"],family=c["family"],mask_pct=mask,method=name,credits=point,
                   decision=reason if name=="tree" else "",eligible=valid(result),
                   saved_vs_c2_pct=gain(ref,result),saved_vs_fixed_pct=gain(methods["fixed"][0],result),
                   **{k:v for k,v in result.items() if k!="decisions"},
                   **{k:result.get("decisions",{}).get(k) for k in ("observed","checks","changes","fallbacks")})


def write(path,rows):
    with path.open("x",newline="") as out:
        writer=csv.DictWriter(out,fieldnames=list(rows[0]),delimiter="\t",lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({k:encoded(v) if type(v) in (dict,list) else "NA" if v is None else v
                             for k,v in row.items()})


def summary(rows):
    for split,mask,method in sorted({(x["split"],x["mask_pct"],x["method"]) for x in rows}):
        sample=[r for r in rows if (r["split"],r["mask_pct"],r["method"])==(split,mask,method)]
        scores=[x["saved_vs_fixed_pct"] for x in sample if x["saved_vs_fixed_pct"] is not None]
        yield dict(split=split,mask_pct=mask,method=method,n=len(sample),
                   invalid=sum(not x["eligible"] for x in sample),n_equivalent=len(scores),
                   mean_pct=mean(scores) if scores else None,regressions=sum(x<0 for x in scores),
                   worst_pct=min(scores,default=None),checks=sum(x["checks"] or 0 for x in sample),
                   changes=sum(x["changes"] or 0 for x in sample),
                   fallbacks=sum(x["fallbacks"] or 0 for x in sample),
                   outside=sum(x["decision"] in ("missing","outside") for x in sample))


def evaluate(production,out):
    expected=json.loads((HERE/"results/lock.json").read_bytes())
    if lock(out)!=expected:
        raise ValueError("lock mismatch")
    gate=json.loads((out/"oracle.json").read_bytes())
    tree=json.loads((out/"tree.json").read_bytes())["tree"]
    cases=scenarios(production)
    if hashed(production)!=gate["input_sha256"] or sha256(encoded(cases).encode()).hexdigest()!=gate["input_plan_sha256"]:
        raise ValueError("new inputs")
    dev={}
    for split,sha in gate["inputs"].items():
        source=out/(split+".jsonl")
        if hashed(source)!=sha:
            raise ValueError("changed development input")
        dev[split]=list(map(json.loads,source.read_text().splitlines()))
    test=matrix(cases,"test",out)
    static=GRID.index(tuple(gate["fixed"]))
    groups=dict(**dev,test=test)
    values=[v for g in groups.values() for r in g for mask in (0,50,100)
            for v in compare(r,tree,static,mask)]
    write(out/"comparisons.tsv",values)
    write(out/"summary.tsv",list(summary(values)))
    save(out/"unseen.json",bounds(test,static))
    failures={}
    for split,g in groups.items():
        for r in g:
            arms=r["arms"]
            failures[r["case"]["name"]]=dict(
                total=len(arms),excluded=sum(not valid(a) for a in arms),
                reasons=Counter(reason for a in arms for reason in a["reasons"]),
                unmet=Counter({k:sum(a["unmet"][k] for a in arms) for k in arms[0]["unmet"]}))
    save(out/"failures.json",failures)
    save(out/"manifest.json",dict(lock=expected,k5_commit="d2e34187354970327c84348bb04cd34e37b64ccb",
          source_kind="simulated",cases=len(cases),grid_size=len(GRID),
          results={k:hashed(out/k) for k in ("oracle.json","tree.json","train.jsonl","validation.jsonl",
                   "test.jsonl","comparisons.tsv","summary.tsv","unseen.json","failures.json")}))


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("production",type=Path)
    cli.add_argument("out",type=Path)
    args=cli.parse_args()
    evaluate(args.production,args.out)
