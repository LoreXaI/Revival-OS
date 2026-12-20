"""Upper bound before any fit. Only two predefined development partitions are opened."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
from statistics import mean

ORDER=("c2","c1","r4")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read(folder, split):
    require(split in ("train","validation"),"sealed partition")
    path=folder/(split+".jsonl")
    require(not path.is_symlink(),"unexpected input link")
    data=path.read_bytes()
    rows=[json.loads(line) for line in data.splitlines()]
    require(rows,"empty split")
    for r in rows:
        require(r["source_kind"]=="simulated" and r["cfg"]["split"]==split,"non-development data")
        require(r["trace_hash"]!=r["prefix_hash"],"reused profile")
        require(set(r["runs"])==set(ORDER),"missing counterfactual")
        demand=r["runs"]["c2"]["demand"]
        for run in r["runs"].values():
            require(run["demand"]==demand,"unequal work offered")
            if not run["reasons"]:
                require(run["completed"]==demand and not any(run["unmet"].values()) and
                        run["cpu_ns"]>0 and run["status"]=="success" and
                        not any(run[k] for k in ("drops","map_errors","holes")),"false eligibility")
    return rows,hashlib.sha256(data).hexdigest()


def valid(r,a):
    return not r["runs"][a]["reasons"]


def cost(r,a):
    return r["runs"][a]["cpu_ns"]


def fixed_on_train(rows):
    common=[r for r in rows if all(valid(r,a) for a in ORDER)]
    require(common,"no common training support")
    return min(ORDER,key=lambda a:(sum(not valid(r,a) for r in rows),
                                   sum(cost(r,a)/cost(r,"c2") for r in common)))


def bound(rows,fixed,floor):
    savings=[]
    wins=Counter()
    for r in rows:
        if valid(r,fixed):
            best=min((a for a in ORDER if valid(r,a)),key=lambda a:cost(r,a))
            gain=100*(cost(r,fixed)-cost(r,best))/cost(r,fixed)
            savings.append(gain)
            if gain>0:
                wins[best]+=1
    require(savings,"no valid fixed baseline")
    return dict(n=len(rows),eligible=len(savings),fixed_invalid=len(rows)-len(savings),
                distinct_traces=len({r["trace_hash"] for r in rows}),
                family_count=len({r["cfg"]["family"] for r in rows}),
                mean_gain_pct=mean(savings),max_gain_pct=max(savings),
                positive=dict(wins),above_floor=sum(g>floor for g in savings))


def evaluate(folder,floor=1.0):
    require(0<=floor<=100,"invalid threshold")
    a,h1=read(folder,"train")
    b,h2=read(folder,"validation")
    for signature in (lambda r:{r["cfg"]["family"]},lambda r:{r["trace_hash"],r["prefix_hash"]},
                      lambda r:set(r["cfg"]["seeds"])):
        require(set().union(*map(signature,a)).isdisjoint(set().union(*map(signature,b))),"split leakage")
    fixed=fixed_on_train(a)
    report={s:bound(rows,fixed,floor) for s,rows in (("train",a),("validation",b))}
    passed=all(x["mean_gain_pct"]>floor and x["fixed_invalid"]==0 for x in report.values())
    return dict(schema="oracle-first-v1",fixed=fixed,threshold_pct=floor,
                decision="REVIEW_OBSERVABILITY" if passed else "NO_GO",
                source_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                inputs={"train":h1,"validation":h2},results=report)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder",type=Path)
    cli.add_argument("out",type=Path)
    cli.add_argument("--threshold-pct",type=float,default=1.0)
    args=cli.parse_args()
    result=evaluate(args.folder,args.threshold_pct)
    with args.out.open("x") as f:
        json.dump(result,f,indent=2,sort_keys=True,allow_nan=False)
        f.write("\n")
    print(result["decision"])
