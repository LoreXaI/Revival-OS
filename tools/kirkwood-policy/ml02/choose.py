"""One depth-two, cost-sensitive diagnostic tree. No iterative hyperparameter search."""
import argparse
import json
from pathlib import Path
from .engine import GRID
from .scan import ORIGINAL, fixed, hashed, save


def objective(rows,index):
    return sum(r["arms"][index]["cpu_ns"]/r["arms"][ORIGINAL]["cpu_ns"] for r in rows)


def learn(rows,depth=0):
    if not rows or any(r["case"]["split"]!="train" for r in rows):
        raise ValueError("development training only")
    action=fixed(rows)
    node={"n":len(rows),"credits":GRID[action]}
    inputs=[r["profile"] for r in rows]
    if depth>=2 or len(rows)<4 or None in inputs:
        return node
    current=objective(rows,action)
    split=None
    for field in sorted(inputs[0]):
        values=sorted({x[field] for x in inputs})
        for limit in values[:-1]:
            left=[r for r in rows if r["profile"][field]<=limit]
            right=[r for r in rows if r["profile"][field]>limit]
            if min(len(left),len(right))<2:
                continue
            cost=objective(left,fixed(left))+objective(right,fixed(right))
            if cost<current-1e-12:
                current=cost
                split=(field,limit,left,right,values)
    if split:
        field,limit,left,right,values=split
        return dict(n=len(rows),feature=field,low=values[0],high=values[-1],threshold=limit,
                    le=learn(left,depth+1),gt=learn(right,depth+1))
    return node


def choose(tree,x):
    if x is None:
        return ORIGINAL,"missing"
    while "feature" in tree:
        value=x.get(tree["feature"])
        if type(value) is not int or not tree["low"]<=value<=tree["high"]:
            return ORIGINAL,"outside"
        tree=tree["le" if value<=tree["threshold"] else "gt"]
    return GRID.index(tuple(tree["credits"])),"leaf"


def fit(folder):
    gate=folder/"oracle.json"
    frozen=Path(__file__).parent/"results/oracle.json"
    if hashed(gate)!=hashed(frozen):
        raise ValueError("oracle must match the preregistered pilot")
    oracle=json.loads(gate.read_bytes())
    for name in ("train","validation"):
        if hashed(folder/(name+".jsonl"))!=oracle["inputs"][name]:
            raise ValueError("counterfactual data changed")
    rows=list(map(json.loads,(folder/"train.jsonl").read_text().splitlines()))
    if list(GRID[fixed(rows)])!=oracle["fixed"]:
        raise ValueError("different fixed comparator")
    tree=learn(rows)
    save(folder/"tree.json",dict(tree=tree,oracle_sha256=hashed(gate),scope="diagnostic only",
                                 fixed=oracle["fixed"],expanded=False))
    print(hashed(folder/"tree.json"))


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder",type=Path)
    fit(cli.parse_args().folder)
