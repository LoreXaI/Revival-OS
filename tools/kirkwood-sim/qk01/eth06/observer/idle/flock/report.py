#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Report each slot and paired total. All durations in nanoseconds."""
import json
from pathlib import Path
from statistics import median
import sys

if not __debug__:
    raise RuntimeError("Run with assertions")
data=json.loads(Path(sys.argv[1]).read_bytes())
out={"fit_allowed":False,"unit":"ns","clock":"CLOCK_MONOTONIC, ARM926 qemu-user"}
groups={}
totals={"calls":0, "successful":0, "blocked_nb":0}
assert data["fit_allowed"] is False
assert len(data["contention"]) == 12
assert all(set(row) == {"busy_A", "busy_C", "drain"} for row in data["contention"])


def add(label, rows):
    assert len(rows)==12
    slots=[]
    key=label[-1] if label.startswith(("empty", "rolling")) else label
    ops={"A":[6], "B":[2,6,8,2], "C":[6,2,6,8,2],
         "busy_A":[6], "busy_C":[6,2,6], "drain":[6,6,8,2]}[key]
    for r in rows:
        assert r["rc"] == (75 if key=="busy_C" else 0)
        if key.startswith("busy_"):
            assert "history_B" not in r and "receipts" not in r
        else:
            assert r["history_B"]>0
            assert r["receipts"] == (0 if key=="A" else 32 if label.startswith("rolling") else 1)
        assert [c["mode"] for c in r["calls"]] == ops
        for i,c in enumerate(r["calls"]):
            failure=key.startswith("busy_") and i==len(ops)-1
            assert (c["rc"],c["error"]) == ((-1,11) if failure else (0,0))
            for field in ("before_ns", "elapsed_ns", "after_ns"):
                assert type(c[field]) is int and c[field]>=0
            totals["calls"]+=1
            totals["blocked_nb" if failure else "successful"]+=1
    for group in zip(*(row["calls"] for row in rows),strict=True):
        first=group[0]
        codes={k:first[k] for k in ("mode","rc","error")}
        assert all(all(c[k]==v for k,v in codes.items()) for c in group)
        slots.append(dict(**codes,**{k:stats([c[k] for c in group])
                                     for k in ("elapsed_ns","before_ns","after_ns")}))
    groups[label]=[sum(c["elapsed_ns"] for c in r["calls"]) for r in rows]
    out[label]=dict(slots=slots,elapsed_ns=stats(groups[label]))


def stats(values):
    assert len(values)==12
    return dict(n=len(values),minimum=min(values),median=median(values),
                maximum=max(values),positive=sum(v>0 for v in values))


for profile in ("empty","rolling"):
    batch=data[profile]
    assert tuple("".join(e["arm"] for e in triple) for triple in batch)==(
        "ABC","BCA","CAB","CBA","ACB","BAC")*2
    for arm in "ABC":
        add(profile+arm, [e for triple in batch for e in triple if e["arm"]==arm])
    for x,y in ("BA","CA","CB"):
        out[profile+x+"-"+y]=stats([a-b for a,b in zip(groups[profile+x],groups[profile+y])])
for name in ("busy_A","busy_C","drain"):
    add(name,[r[name] for r in data["contention"]])
assert totals == {"calls":336, "successful":312, "blocked_nb":24}
out["counts"]=totals
print(json.dumps(out,indent=2,sort_keys=True))
