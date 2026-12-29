"""Exploratory 192 MiB only. Never feed into model or held-out test."""
from pathlib import Path
import json
import sys
import learn
from boot import matrix
from score import contrast,check,dump
from reduce import acquire,reduce_cell


def report(boots):
    check(len(boots)==2 and {b["start"]["mode"] for b in boots}=={"start","return"},"orders")
    results=[]
    for b in boots:
        expected=matrix("creative",192)
        if b["start"]["mode"]=="return":
            expected.reverse()
        check(b["size"]==393088 and b["start"]["tag"]=="C4" and
              expected==[tuple(c["params"]) for c in b["cells"]],"matrix")
        groups={}
        for c in b["cells"]:
            r=reduce_cell(b["size"],c)
            r["order"]=b["start"]["mode"]
            r["hist"]={v:sum((x&31)==v for x in c["STATES"][0]) for v in range(32)
                       if any(x&31==v for x in c["STATES"][0])}
            groups.setdefault(r["case"],{})[r["mask"]]=r
        for group in groups.values():
            for r in group.values():
                r["vs_R"]=contrast(r,group[learn.R])
                r["vs_C4"]=contrast(r,group[0])
                results.append(r)
    return results


if __name__=="__main__":
    out=Path(sys.argv[1])
    if len(sys.argv)>2:
        boots=[acquire(Path(p)) for p in sys.argv[2:]]
        dump(out/"creative.json",boots)
    print(json.dumps(report(json.loads((out/"creative.json").read_text())),indent=2,sort_keys=True))
