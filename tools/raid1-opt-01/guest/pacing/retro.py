#!/usr/bin/env python3
"""Descriptive robustness of the original 64 deliveries, preserving the two REF blocks."""
from hashlib import sha256
import json
from pathlib import Path
import sys


def require(expr, why):
    if not expr:
        raise ValueError(why)


def p95(x):
    return sorted(x)[(95*len(x)+99)//100-1]


def describe(x):
    require(len(x)==64 and min(x)>0,"reader")
    y=sorted(x,reverse=True)
    return dict(total=sum(x),first=x[0],p95=p95(x),p95_no_start=p95(x[1:]),
                descending_top8=y[:8],indices_top4=[i+1 for i in sorted(range(64),key=x.__getitem__,reverse=True)[:4]],
                sum_top4=sum(y[:4]),over_5_8_10ms=[sum(t>v*1000000 for t in x) for v in (5,8,10)],
                quarter_totals=[sum(x[k:k+16]) for k in range(0,64,16)])


def compare(x,ref):
    def without(v,i):
        return p95(v[:i]+v[i+8:])
    delta=[without(x,i)-without(ref,i) for i in range(57)]
    return dict(p95_delta=p95(x)-p95(ref),p95_no_start_delta=p95(x[1:])-p95(ref[1:]),
                worst4_delta=sum(sorted(x)[-4:])-sum(sorted(ref)[-4:]),
                deletions8_positive=sum(d>0 for d in delta),range8=[min(delta),max(delta)],
                delta_by_descending_rank3_4_5=[a-b for a,b in zip(sorted(x)[-3:-6:-1],sorted(ref)[-3:-6:-1])])


def replay(root, published):
    original=published.read_bytes()
    pins=json.loads(original)["groups"]["orders"]
    rows=[]
    for i,tag in enumerate(("REF","BITMAP","C4","LDMIA","LDMIA","C4","BITMAP","REF")):
        data=(root/f"{i:02}-{tag}"/"console").read_bytes()
        digest=sha256(data).hexdigest()
        require(digest==pins[i]["pins"]["console"] and pins[i]["tag"]==tag, "archive")
        lines=[s for s in data.decode().splitlines() if s.startswith("READER ")]
        require(len(lines)==1, "reader count")
        x=list(map(int,lines[0].split()[1:]))
        detail=describe(x)
        record=pins[i]["metrics"]["mixed"]
        require(detail["total"]/1e6==record["reader_ms"] and detail["p95"]/1e6==record["reader_p95_ms"],"publication")
        rows.append(dict(tag=tag,digest=digest,x=x,detail=detail))
    for i in range(1,7):
        rows[i]["contrast"]=compare(rows[i]["x"],rows[0 if i<4 else 7]["x"])
    return dict(unit="ns",published_sha256=sha256(original).hexdigest(),rows=rows)


if __name__=="__main__":
    print(json.dumps(replay(Path(sys.argv[1]),Path(sys.argv[2])),indent=2,sort_keys=True))
