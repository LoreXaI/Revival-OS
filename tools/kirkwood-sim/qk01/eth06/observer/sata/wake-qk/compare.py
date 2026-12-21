#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare role-level, synthetic ARM926 observations. No device input."""
import json,sys
from pathlib import Path
if not __debug__:
    raise RuntimeError("Run with assertions enabled")
def load(s):
    return json.loads(Path(s).read_bytes())
a,b=map(load,sys.argv[1:3])
pa,pb=map(load,sys.argv[3:5])
override=pb["changes"].pop("/usr/sbin/revival-storage-health")
assert pa==pb
assert a["fit_allowed"] is b["fit_allowed"] is False
assert a["count"]==b["count"]==56
m,n=a["scenarios"],b["scenarios"]
expected={"match","none","early","young","youngio","age75"}
unchanged={"age76","direct","direct0","back"}
assert set(m)==set(n)==expected|unchanged
out={"stock":pa["/usr/sbin/revival-storage-health"],"test":override,
     "fixture":"QK-01 ARM926, synthetic /sys, uptime and SMART", "fit_allowed":False,
     "verified_per_image":56,"cases":{}}
for name,x in m.items():
    y=n[name]
    when={"age75":"3410","age76":"3411"}.get(name,"3401")
    assert set(x)==set(y)
    assert all(v["evaluated"] and len(v["roles"])==2 for v in [*x.values(),*y.values()])
    assert [r["power"] for r in x["3335"]["roles"]]==["standby"]*2
    for t,row in x.items():
        assert row["roles"][0]==y[t]["roles"][0],(name,t)
        if int(t)<int(when):assert row==y[t]
    for arm in (x,y):
        assert [r["power"] for r in arm["3434"]["roles"]]==["standby"]*2
        assert all(not r["smart"] and r["attr"] is None for r in arm["3434"]["roles"])
        if not name.startswith("direct"):
            z=arm["3368"]["roles"][1]
            assert z["power"]=="unknown" and not z["smart"] and z["attr"] is None
            assert arm["3368"]["fan"]==["fallback"]
        assert arm["3368"]["roles"][0]["wakes"]==1
        assert arm["3368"]["roles"][0]["cause"]=="block-io"
    u,v=x[when]["roles"][1],y[when]["roles"][1]
    assert u["activity"]==v["activity"] and u["reads"]==v["reads"]
    if name in unchanged:
        assert x==y
        assert u["wakes"]==int(name.startswith("direct"))
    else:
        assert u["wakes"]==0 and v["wakes"]==1 and y["3434"]["roles"][1]["wakes"]==1
        assert u["cause"] is None and v["cause"]==("block-io" if name in ("match","youngio") else "unknown")
        assert u["smart"]==(name=="match") and v["smart"]
        assert v["attr"]==int(when) and v["temperature"]==31
        assert v["acquired"]==2
        assert y[when]["fan"]==["31","31"]
    out["cases"][name]=dict(t=int(when),activity=u["activity"],cause=[u["cause"],v["cause"]],
      wakes=[u["wakes"],v["wakes"]],acquisitions=[u["acquired"],v["acquired"]],
      attribute=[u["attr"],v["attr"]],fan=[x[when]["fan"],y[when]["fan"]])
print(json.dumps(out,indent=2,sort_keys=True))
