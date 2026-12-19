"""Reproduce the atomic vs timed experiment; outputs are local and immutable."""
import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess

from adapters.k5_ethernet import add_physical
from adapters.sim05 import record
from dataset import Campaign, _load
from dataset.k5 import hash_file, write, validate
from dataset.rules import check, encode
from profiles.sim05 import cases
from profiles.workloads import STAGES
from runner import ROOT, inputs


def metadata():
    def git(*args):
        return subprocess.check_output(["git",*args],cwd=ROOT,text=True).strip()
    paths=["devices/mac.py","devices/edma.py","core/orion.py","core/clock.py","core/lab.py","core/timed.py","devices/timed_mac.py",
           "adapters/storage_roles.py","adapters/sim05.py","profiles/sim05.py","dataset/k5.py","sim05.py",
           "adapters/k5_ethernet/__init__.py","adapters/k5_ethernet/sources.json","adapters/k5_ethernet/plan.json",
           "adapters/k5_ethernet/additions.jsonl","contracts/k5-v1/schema.json"]
    refs=inputs()+[dict(path=p,sha256=hash_file(ROOT/p)) for p in paths]
    return dict(git_sha=git("rev-parse","HEAD"),dirty=bool(git("status","--porcelain")),
                source_refs=refs,license="GPL-3.0-or-later")


def migrate(old=None):
    """The supported v1 source is the published 76-window physical population."""
    c=Campaign()
    add_physical(c)
    if old is not None:
        _,data=_load(old)
        check(len(data["runs"])==76 and all(r["source_kind"]=="physical" for r in data["runs"]),
              "expected v1 physical campaign")
        for table,rows in data.items():
            check(sorted(map(encode,rows))==sorted(map(encode,c.data[table][:len(rows)])),
                  "unexpected v1 acquisition "+table)
    return c


def generate(path,small=False,old=None):
    meta=metadata()
    c=migrate(old)
    matrix,polls=[],[]
    for case in cases(small):
        for stage,_ in STAGES:
            row,rows=record(c,case,stage)
            matrix.append(row)
            polls.extend(rows)
    info=write(path,c,matrix,polls,**meta)
    print("simulated",Counter(r["status"] for r in matrix),"timings",len(polls),
          "decisions",len(c.data["decisions"]))
    return info


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action",choices=("full","sample","validate"))
    cli.add_argument("path",type=Path)
    cli.add_argument("--physical-v1",type=Path)
    args=cli.parse_args()
    if args.action=="validate":
        result=validate(args.path)
    else:
        result=generate(args.path,args.action=="sample",args.physical_v1)
    print(json.dumps(result,sort_keys=True))
