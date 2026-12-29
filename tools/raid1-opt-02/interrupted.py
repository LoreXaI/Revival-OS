#!/usr/bin/env python3
"""Read only excluded check prefixes with a verified release."""
import argparse
import json
from pathlib import Path
from plateau import solo, enrich, validate_limits, module_notes, need, FREEZE


def prefix(root, pin):
    solo.verify(root,pin)
    def read(name):
        return json.loads((root/(name+".json")).read_bytes())
    gate = read("gate")
    plan = gate["plan"]
    result = read("result")
    ctrl = read("controller")
    need(result["timing_eligible"] is False and result["remote_cleanup_verified"] is True
         and ctrl["final"]=="cancelled_verified","only excluded and released")
    need(gate["id"]==root.name and gate["a_freeze_sha256"]==FREEZE and
         plan["campaign"]=="RAID1-OPT-02" and plan["samples"]==[2,9,2],"profile")
    module_notes(plan,plan["variant"])
    active = [json.loads(row) for row in (root/"check.jsonl").read_bytes().splitlines()]
    before,after = solo.idle(root,"before"),solo.idle(root,"after")
    validate_limits(before,active,after,None)
    need(2<=len(active)<9,"incomplete series")
    timeline = [(s.split()[0],int(s.split()[1])) for s in (root/"events").read_text().splitlines()]
    reason = timeline[4][0] if len(timeline) == 8 else None
    if reason == "STOP":
        need(read("check.clock")["rc"] != 0 and not ctrl["verified"] and ctrl["issues"],
             "missing acquisition failure")
    need(reason in ("GUARD", "STOP") and
         [k for k,t in timeline]==["ARMED","GO","ACK","READY",reason,"CANCEL","RELEASE","FINAL"],
         "veto sequence")
    bounds = dict(timeline)
    need(bounds["READY"] <= active[0]["uptime"]*1000 and
         active[-1]["uptime_end"]*1000 <= bounds[reason],"active brackets")
    rows = before+active+after
    need(all(r["boot_sha256"]==plan["identity"] and r["array_diskseq"]==rows[0]["array_diskseq"]
             and [m["diskseq"] for m in r["members"]]==[m["diskseq"] for m in rows[0]["members"]]
             for r in rows),"sample identity")
    need(all(a["uptime_end"]<b["uptime"] for a,b in zip(rows,rows[1:])),"sample ordering")
    def measure(f):
        stats=solo.plateau(f[0],f[-1])
        enrich(stats,f)
        return stats
    return dict(use="excluded prefix only",timing_eligible=False,parent_sha256=pin,
                variant=plan["variant"],termination=reason,mem_available_KiB=[r["mem_available_kib"] for r in rows],
                count=len(active),last_snapshot_to_termination_ms=bounds[reason]-active[-1]["uptime_end"]*1000,
                prefix=measure(active),segments=[measure([a,b]) for a,b in zip(active,active[1:])])


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("archive",type=Path)
    cli.add_argument("pin")
    args=cli.parse_args()
    print(json.dumps(prefix(args.archive,args.pin),indent=2))
