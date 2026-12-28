# SPDX-License-Identifier: GPL-3.0-or-later
"""Read only sealed, local, flat archives. No device or control channel."""
import argparse
from collections import Counter
import json
from hashlib import sha256
from pathlib import Path
from .monitor96 import require
from .plateau import screen
from .transfer import read

MILESTONES = "ARMED GO ACK READY STOP CANCEL RELEASE FINAL".split()
FORECAST = "5335aa8197c0d8933af6219d8594b1883168211cd5d8abbcc09392abb403d3ca"
OWNER = "3dab4b9773264992180f28800737e0e0d5fc4c1730127c03e267101ae97b438c"


def digest(data):
    return sha256(data).hexdigest()


def snapshot(rec):
    h = rec["fields"]
    if not h:
        require(rec["rc"] != 0 and not rec.get("threads"), "empty success")
        return dict(query=rec["query_sha256"], rc=rec["rc"], observed=[],
                    no_frame=True, transport_cause="no_route" if rec.get("transport_cause")=="no_route" else None,
                    elapsed_s=round((rec["end_ns"]-rec["begin_ns"])/1e9,3))
    now = float(h["uptime_begin"].split()[0])
    threads = Counter((t["name"],t["nice"],t["policy"],t["rt_priority"])
                      for t in rec.get("threads",[]))
    result = dict(query=rec["query_sha256"], rc=rec["rc"], action=h["sync_action"],
                  established_445_2049=list(map(int,h["connections"].split())),
                  states=[h[f"power_{i}"] for i in range(2)],
                  observed=[dict(role=r,nice=n,policy=p,rt_priority=t,threads=c)
                            for (r,n,p,t),c in sorted(threads.items())])
    if "ge0" in h:
        carrier,mbps,duplex = h["ge0"].split()
        require(duplex in ("full","half"),"GE0")
        result["link"]=dict(ge0_carrier=int(carrier),Mbps=int(mbps),duplex=duplex,
                            ge1_carrier=int(h["ge1_carrier"]))
    if "thermal_before" in h:
        stamp,x,t,y,u = map(int,h["thermal_before"].split())
        result["stable_thermal"] = (h["thermal_before"] == h["thermal_after"]
                                    if "thermal_after" in h else None)
    elif "publication" in h:
        stamp = int(h["publication"])
        (x,t),(y,u) = (map(int,h[f"attribute_{i}"].split()) for i in range(2))
    else:
        return result
    result.update(publication_age_s=int(now)-stamp,attribute_age_s=[int(now)-x,int(now)-y],
                  cached_temperature_C=[t,u])
    return result


def sequence(records):
    out=[]
    previous=last_received=None
    for raw in records:
        rec = json.loads(raw)
        h = rec["fields"]
        s = snapshot(rec)
        s["sha256"]=digest(raw)
        if not h:
            previous=None
            out.append(s)
            continue
        if last_received is not None:
            s["same_boot_and_geometry_as_last_frame"]=all(h[k]==last_received[k] for k in ("boot","geometry"))
        last_received=h
        if previous is not None:
            require(previous["boot"]==h["boot"] and h["geometry"]==previous["geometry"],"different device")
            if "uptime_end" in previous:
                s["since_previous_end_s"]=round(float(h["uptime_begin"].split()[0])-
                                               float(previous["uptime_end"].split()[0]),2)
                require(s["since_previous_end_s"]>0,"order")
        previous=h
        out.append(s)
    return dict(schema="phy01-md-edges-1", edges=out,
                scope="Selected tasks. Missing entries are unknown. Ages use the integer start clock. No continuous idle claim.")


def milestones(raw, pc):
    remote=raw.splitlines(keepends=True)
    stamped=[row.split(b" ",1) for row in pc.splitlines(keepends=True)]
    require([r[1] for r in stamped]==remote,"wire")
    records=[row.decode("ascii").split() for row in remote]
    require([row[0] for row in records]==MILESTONES and
            all(len(r)==2 for r in records[:-1]) and records[-1][2:]==["cancelled_verified"],"order")
    wall=[int(r[0]) for r in stamped]
    ts=[int(r[1]) for r in records]
    for clock in (wall,ts):
        require(clock==sorted(clock) and clock[0]>=0,"backwards")
    require(ts[3]-ts[2]>=35000 and ts[4]-ts[1]<=210000 and ts[6]-ts[5]>=2000,"guard")
    return dict(zip(MILESTONES,[x-ts[0] for x in ts])),wall


def replay(folder, pin, gate):
    hashes=read(folder/"manifest.json",pin)
    require(set(hashes)=={p.name for p in folder.iterdir()}-{"manifest.json"},"scope")
    files={}
    for name,value in hashes.items():
        path=folder/name
        require(not path.is_symlink() and path.is_file(),"file")
        raw=path.read_bytes()
        require(digest(raw)==value,"digest")
        files[name]=raw
    require(hashes["gate.json"]==gate,"gate")
    auth=json.loads(files["gate.json"])
    plan=auth["plan"]
    require(auth["a_freeze_sha256"]==FORECAST and
            all(auth[k] is True for k in ("authorizes_load","authorization","bench_stop_confirmed")) and
            plan["limits_change"] is False and plan["concurrent_client"] is False and
            plan["max_s"]==210 and plan["input_sha256"]["custody"]==OWNER,"scope")
    status=json.loads(files["result.json"])
    require(status["state"]=="released" and status["remote_cleanup_verified"] is True,"release")
    events,wall=milestones(files["events"],files["events.pc"])
    require(not files["ssh.stderr"].strip(),"transport")
    ctrl=json.loads(files["controller.json"])
    require(ctrl["verified"] is True and not ctrl["issues"] and ctrl["status"]==0,"control")
    stacks=[]
    for i,stem in enumerate(("idle-before","check","idle-after")):
        clock=json.loads(files[stem+".clock.json"])
        require(clock["rc"]==clock["stderr_lines"]==0 and clock["begin_ns"]<clock["end_ns"],"sample")
        require([clock["end_ns"]<wall[0],
                 wall[3]<=clock["begin_ns"]<clock["end_ns"]<=wall[4],
                 wall[-1]<=clock["begin_ns"]][i],"envelope")
        rows=[json.loads(line) for line in files[stem+".jsonl"].splitlines()]
        require(all(r["boot_sha256"]==plan["identity"] for r in rows),"boot")
        stacks.append(rows)
    report=screen(*stacks)
    report.update(manifest_sha256=pin,verified_files=len(files),gate_sha256=gate,
                  elapsed_from_armed_ms=events,runner_eligible=status["timing_eligible"],
                  no_writes=all(not disk["write_sectors"] and not disk["write_ios"]
                      for k in ("before","solo","after") for disk in
                      [report[k]["array"],*report[k]["members"]]))
    return report


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    cmd=parser.add_subparsers(dest="action",required=True)
    cmd.add_parser("edges").add_argument("files",type=Path,nargs="+")
    check=cmd.add_parser("check")
    check.add_argument("archive",type=Path)
    check.add_argument("manifest")
    check.add_argument("gate")
    a=parser.parse_args()
    data=(sequence(p.read_bytes() for p in a.files) if a.action=="edges"
          else replay(a.archive,a.manifest,a.gate))
    print(json.dumps(data,sort_keys=True,indent=2,allow_nan=False))
