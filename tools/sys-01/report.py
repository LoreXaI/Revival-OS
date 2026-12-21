# SPDX-License-Identifier: GPL-3.0-or-later
"""Public service comparison. Never assign guest time to the NAS."""
from collections import Counter
import json
from pathlib import Path
from statistics import median
import sys
from trial import ARMS, CASES, FILES, ROOT, digest


def need(test):
    if not test:
        raise ValueError("invalid guest coverage or experiment identity")


def replay(data):
    need(data["schema"]=="sys-01-guest-v1" and data["fit_allowed"] is False
         and data["physical"] is False)
    need(data["fields"]==["processes","threads","exec","wake","switch_out","guest_runtime_ns"])
    for arm,changes in ARMS.items():
        for key,(path,_,original) in FILES.items():
            value=digest((ROOT/"buildroot"/path).read_bytes()) if key in changes else original
            need(data["pins"][arm][key]==value)
    need(data["cases"].keys()==CASES.keys())
    cases=data["cases"]
    need(len({c["trace_sha256"] for c in cases.values()})==len(CASES))
    results={}
    for label,c in cases.items():
        arm, mask, temp, shift=CASES[label]
        need((c["arm"],c["mask"],c["mc"],c["shift"])==CASES[label])
        need(all(s.endswith("/0") for s in c["exit_codes"]))
        times=[0,8,11,30,60,300]
        need(c["creation_deltas"][0]==0 and len(c["creation_deltas"])==len(times))
        for t,x in zip(times,c["marker_ns"],strict=True):
            need(abs(t*10**9-x)<10**8)
        out=results[label]={"births":{}}
        for i,k in enumerate(("8","tail","30","60","300"),1):
            values=c["windows"][k]
            for row in values.values():
                need(len(row)==6 and all(type(n) is int and n>=0 for n in row))
            count=sum(v[0]+v[1] for v in values.values())
            need(count==c["creation_deltas"][i]-(c["creation_deltas"][1] if k=="tail" else 0))
            out["births"][k]=count
        out["guest_cpu_ns"]=sum(v[-1] for v in values.values())
        need(("web_cycles" in c)==bool(mask&32) and ("cycles" in c)==bool(mask&1))
        if mask&32:
            web=c["web_cycles"]
            expected=[30,6] if "web" in ARMS[arm] else [36,8]
            need(web["cycles"]>60 and web["patterns"]==[[*expected,1,2,web["cycles"]]])
            out["web"]=web
        if mask&1:
            cycles=c["cycles"]
            types=(12,22) if "fan" in ARMS[arm] else (15,31)
            need(len(cycles)>40)
            for duration,creates,pic,code in cycles:
                need(duration>pic>0 and creates in types and code in ("32","33","34","35"))
            out["thermal"]=dict(period_ns=median(x[0] for x in cycles),
                                command=Counter(x[3] for x in cycles),
                                births=Counter(str(x[1]) for x in cycles))
        for name in ("storage","cron_health","events","discovery"):
            rows=[r for r in c["subtrees"] if r["group"]==name]
            need(sum(r["created"] for r in rows)==sum(values.get(name,[0,0])[:2]))
            if not rows:
                continue
            if name=="discovery":
                out[name]=dict(calls=len(rows),readlink=sum(r["readlink"] for r in rows))
                continue
            kinds=Counter()
            for row in rows:
                if not row["complete"]:
                    kinds["edge"]+=1
                elif row["locks"]==[0,0] and row["protection"]==[0]:
                    kinds["evaluated"]+=1
                elif row["locks"] in ([256],[0,256]) and not row["protection"]:
                    kinds["first_lock" if len(row["locks"])==1 else "second_lock"]+=1
                else:
                    raise ValueError("unknown protection path")
            out[name]=kinds
        # The sampler ends by publishing status, thermal and protection-input,
        # in that order. Use the second-to-last successful mv exit as a proxy.
        stamps=[]
        for r in c["subtrees"]:
            if (r["group"] in ("storage","cron_health") and r["complete"]
                    and r["protection"]==[0]):
                need(len(r["moves"])>=3)
                stamps.append(r["moves"][-2])
        if stamps:
            need(all(0<x<=c["marker_ns"][-1] for x in stamps))
            need(all(x<y for x,y in zip(stamps,stamps[1:])))
            out["thermal_publication_proxy_ns"]=stamps
            out["max_internal_gap_ns"]=max((b-a for a,b in zip(stamps,stamps[1:])),default=None)
    return dict(schema="sys-01-results-v1",fit_allowed=False,physical=False,
                promotion=False,windows=len(CASES)*5,results=results)


if __name__=="__main__":
    print(json.dumps(replay(json.loads(Path(sys.argv[1]).read_bytes())),sort_keys=True,indent=2))
