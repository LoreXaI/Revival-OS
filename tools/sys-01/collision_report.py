# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify separate forced-contention cases, including downstream publication."""
from collections import Counter
import json
from pathlib import Path
import sys
from sync_reduce import need
from sync_trial import ARMS


def summarize(rows):
    need(set(rows)==set(ARMS),"arms")
    result={}
    for arm,lines in rows.items():
        cases={}
        for line in lines:
            if line.startswith("CASE "):
                key=line.split()[1]
                need(key not in cases,"duplicate")
                cases[key]=[]
            else:
                cases[key].append(line)
        need(list(cases)==["shared","held","stopping","evaluator","release","interrupted"],"sequence")
        arm_result={}
        for name,log in cases.items():
            items=[entry.split() for entry in log if entry.startswith("QKS ")]
            ops=Counter(fields[4] for fields in items)
            sources={fields[2]:fields[3] for fields in items if fields[4]=="begin"}
            need(len(sources)==ops["begin"]==(2 if name=="shared" else 1),"begin")
            need(not ops["lock_error"],"lock")
            complete=ops["published"]
            need(ops["commit"]==(complete if arm=="central" else 0),"generation")
            need(complete==ops["evaluated"]==ops["end"],"closure")
            need(all(fields[5]=="0" for fields in items if fields[4]=="evaluated"),"rc")
            if name=="shared":
                need(set(sources.values())=={"thermal","sample"} and ops["busy"]>=2,"busy")
                if arm=="central":
                    winners=[r for r in items if r[4]=="admitted"]
                    need(len(winners)==1 and winners[0][5]=="thermal","thermal demand")
                    need({r[5] for r in items if r[4]=="claim"}==set(sources),"coverage")
                    need(complete==ops["delegated"]==1,"merge")
                elif arm=="retry":
                    need(complete+ops["skipped"]==2 and ops["delegated"]==0,"retry")
                else:
                    need(ops["skipped"]==2 and complete==0,"baseline")
            if name=="held":
                need(complete==ops["power"]==ops["smart"]==0 and ops["skipped"]==1,"held")
            if name=="stopping":
                need(complete==ops["power"]==ops["smart"]==0,"stopped")
                need(ops["stopping"]+ops["skipped"]==1,"stop")
            if name in ("evaluator","release"):
                need(log[-1]==("SAME" if name=="evaluator" else "CHANGED") and complete==1,"hidden skip")
            if name=="interrupted":
                need(ops["admitted"]==1 and ops["disk"]==2 and not complete,"partial publication")
            arm_result[name]={k:ops[k] for k in ("begin","busy","published","skipped","delegated",
                                                 "power","smart","commit","evaluated")}
            if name in ("evaluator","release"):
                arm_result[name]["protection_status_changed"]=log[-1]=="CHANGED"
        result[arm]=arm_result
    return result


if __name__=="__main__":
    print(json.dumps(summarize(json.loads(Path(sys.argv[1]).read_text())),indent=2,sort_keys=True))
