#!/usr/bin/env python3
"""Within-order comparisons. Preserve the observed timing and cost for each cell."""
from pathlib import Path
import json
import sys

from reduce import load,require
from experiment import base


def key(x):
    return x["policy"],x["probe"],x["depth"]


def change(ref,x):
    rate=x["raid_MiB_s"]/ref["raid_MiB_s"]
    p=x["p95_ms"]/ref["p95_ms"]
    duration=x["reader_ms"]/ref["reader_ms"]
    cpu=x["busy"]/ref["busy"]
    return dict(cpu_saved_pct=100*(1-cpu),p95_delta_pct=100*(p-1),
                duration_delta_pct=100*(duration-1),speed_delta_pct=100*(rate-1),
                matched=abs(rate-1)<=.05,passes=cpu<=.95 and rate>=.95 and p<=1.05 and duration<=1.05)


def grid(root):
    stamp=base.sha(root/"DEPTH.md")
    require(stamp==base.sha(Path(__file__).with_name("DEPTH.md"))==
            "40bcab27d03affe36a88a303d726ec4b94e6c1faa5daca5fef9c72a33b5e9be5","depth plan")
    boots=[]
    pairs=[]
    for mode,tags in (("ascending",("REF","C4")),("descending",("C4","REF"))):
        results={}
        for i,tag in enumerate(tags):
            b=load(root/mode/f"{i:02}-{tag}",tag,mode)
            boots.append(b)
            results[tag]={key(x):x for x in b["rows"]}
            require(len(results[tag])==12,"depth matrix")
        for tag,test in results.items():
            for (policy,probe,depth),row in test.items():
                ref=results["REF"]
                pairs.append(dict(order=mode,tag=tag,policy=policy,probe=probe,depth=depth,
                         vs_native_ref4=change(ref[("native",probe,4)],row),
                         vs_same_policy_ref4=change(ref[(policy,probe,4)],row),
                         vs_same_policy_own4=change(test[(policy,probe,4)],row),
                         vs_same_depth_ref=change(ref[key(row)],row)))
    require(all(b["boot"]==boots[0]["boot"] and b["timeline"]==boots[0]["timeline"] for b in boots),"inputs")
    return dict(plan=stamp,boots=boots,contrasts=pairs)


if __name__=="__main__":
    print(json.dumps(grid(Path(sys.argv[1])),indent=2,sort_keys=True))
