# SPDX-License-Identifier: GPL-3.0-or-later
"""MEM-02. Factorial copy costs, paired by seed, with no transfer to production."""
import argparse
import json
from pathlib import Path

from ram import cache_report as cache, study
from mem02.plan import OFFSETS, SIZES, plan
from mem02 import words


def validate(rows, design, offsets, replicas):
    steps = design["steps"]
    study.check(isinstance(rows,list) and len(rows)==len(steps), "incomplete grid")
    last = -1
    for step,row in zip(steps,rows):
        cache.validate(step,row,offsets=offsets,replicas=replicas)
        study.check(row["start_ns"] >= last and row["cpu_ns"]>0, "time/order")
        last=row["end_ns"]


DESIGNS = {"mem02-copy-v1": (plan, OFFSETS, (1,2,3,4)),
           "mem02-words-v1": (words.plan, words.PAIRS, (1,2)),
           "mem02-layout-v1": (words.layout_plan, words.LAYOUT, (1,2))}


def compact(rows, schema="mem02-copy-v1"):
    design,offsets,replicas = DESIGNS[schema]
    validate(rows,design(),offsets,replicas)
    origin=rows[0]["start_ns"]
    return dict(schema=schema, source_kind="physical", fit_allowed=False,
                fields=list(FIELDS), samples=[[r["start_ns"]-origin, *(r[k] for k in FIELDS[1:])] for r in rows])


FIELDS=("start_ns","wall_ns","cpu_ns","minflt","majflt","nvcsw","nivcsw")


def check_samples(data, schemas):
    study.check(isinstance(data,dict) and set(data)=={"schema","source_kind","fit_allowed","fields","samples"}
                and type(data["schema"]) is str and data["schema"] in schemas
                and type(data["samples"]) is list and data["samples"]
                and all(type(sample) is list and len(sample)==len(FIELDS)
                        and all(type(v) is int for v in sample) for sample in data["samples"]) and data["source_kind"]=="physical"
                and data["fit_allowed"] is False and data["fields"]==list(FIELDS)
                and data["samples"][0][0]==0, "physical contract")

def unpack(data):
    check_samples(data, DESIGNS)
    design,offsets,replicas=DESIGNS[data["schema"]]
    rows=[]
    for step,sample in zip(design()["steps"],data["samples"],strict=True):
        _,size,s,d,rep = step["argv"]
        size=int(size)
        n=(8*study.MIB+size-1)//size
        r=dict(zip(FIELDS,sample,strict=True))
        r.update(operation="copy",size_B=size,span_B=4*study.MIB,stride_B=(size+63)//64*64,
                 src_offset=int(s),dst_offset=int(d),seed=int(rep),replica=int(rep),
                 schema="qk-cache-v1",verified=True,accesses=n,logical_B=n*size,traffic_B=2*n*size,
                 cpu_start_ns=0,cpu_end_ns=r["cpu_ns"],end_ns=r["start_ns"]+r["wall_ns"],
                 ns_per_access=r["wall_ns"]/n)
        rows.append(r)
    validate(rows,design(),offsets,replicas)
    return rows


def by_size(rows):
    validate(rows,plan(),OFFSETS,(1,2,3,4))
    out={}
    for size in SIZES:
        cells={}
        for src,dst in OFFSETS:
            group=[r for r in rows if (r["size_B"],r["src_offset"],r["dst_offset"])==(size,src,dst)]
            cells[f"{src}{dst}"]=dict(cpu_ns_B=cache.ratio(group,"cpu_ns","logical_B"),
                                      wall_ns_B=cache.ratio(group,"wall_ns","logical_B"),
                                      context_switches=[r["nvcsw"]+r["nivcsw"] for r in group])
        effects={}
        for a,b in (("00","01"),("00","10"),("00","11"),("01","11"),("10","11")):
            effects[f"{b}-{a}"]=cache.compare(cells[a]["cpu_ns_B"],cells[b]["cpu_ns_B"])
        out[str(size)]=dict(cells=cells,cpu_contrasts=effects)
    return out


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("input",type=Path)
    args=cli.parse_args()
    source=json.loads(args.input.read_text(),object_pairs_hook=study.unique)
    rows=unpack(source)
    if source["schema"]=="mem02-words-v1":
        from mem02.sensitivity import simulate
        result=simulate(rows)
    elif source["schema"]=="mem02-layout-v1":
        from mem02.sensitivity import workspace
        result=workspace(rows)
    else:
        result=by_size(rows)
    print(json.dumps(result, indent=2, allow_nan=False))
