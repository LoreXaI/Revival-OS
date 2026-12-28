# SPDX-License-Identifier: GPL-3.0-or-later
"""Paired controls around the single, predeclared receiver observation."""
import json
from pathlib import Path
import sys
from qk01.eth06.f6_smb.extras94 import verify
from .smb import ZERO, MIB, admitted, require, split
from qk01.eth06.peer92.receive94 import read as timeline
from .closure import PIN, REVIEW
from .transfer import PRIOR, PUBLIC


def verify_auth(gate):
    require(gate["a_freeze_sha256"]==PRIOR and all(gate[k] is True for k in
            ("authorization","authorizes_load","bench_stop_confirmed")), "approval")


def describe(rows):
    require([r["arm"] for r in rows]==["off-before","on","off-after"] and
            len({r["manifest_sha256"] for r in rows})==3,"controls")
    result={}
    for key in ("app_ns","max_gap_ns","first_ns","worker_ms","busy_ns"):
        before,on,after=[r[key] for r in rows]
        result[key]=dict(on_minus_control_midpoint=on-(before+after)/2,
                         control_drift=after-before,inside=min(before,after)<=on<=max(before,after))
    return result


def reduce(block, pin):
    require(not block.is_symlink() and not any(p.is_symlink() for p in block.rglob("*")), "link")
    files=verify(block,pin)
    def get(name):
        require(name in files,"not sealed")
        return json.loads((block/name).read_bytes())
    gate=get("gate.json")
    verify_auth(gate)
    result=get("result.json")
    plan=gate["plan"]
    identity=json.loads((PUBLIC/"identity.json").read_text())
    require(gate["session_id"]==block.name==result["id"] and
            plan["boot_sha256"]==result["boot_sha256"] and plan["gro"]=="on" and
            plan["p1_sha256"]==identity["p1_image_sha256"] and
            plan["kernel_notes_sha256"]==identity["kernel_notes_sha256"] and
            plan["reference_manifest_sha256"]==PIN and plan["reference_review_sha256"]==REVIEW and
            plan["security"]=="SMB3.11 CCM mandatory" and plan["fixture_sha256"]==ZERO and
            plan["network"]=="GE0-R8000-Ryzen" and not plan["fit_allowed"] and
            not plan["storage_io_allowed"] and plan["stop_on_veto"] and
            [r["observer"] for r in plan["rows"]]==["off-before","on","off-after"],"setup")
    output=dict(schema="phy01-igb-1",fit_allowed=False,source_sha256=pin,artifacts=len(files),
                rows=[],stop=None,perturbation=None)
    previous=None
    for i,window in enumerate(result["windows"]):
        spec=plan["rows"][i]
        mode=spec["observer"]
        name=window["id"]
        require(name==block.name+"-"+mode==spec["id"] and window["mode"]==mode and
                spec["variant"]=="Direct120" and spec["bytes"]==49*MIB and
                spec["arm"]=="D" and spec["qd"]==spec["gets"]==1 and spec["cap"]==MIB and
                window==get(mode+"-status.json") and window["observer"]==(mode=="on"),"geometry")
        if window["status"]!="pass":
            require(i+1==len(result["windows"]), "continued")
            output["stop"]=mode
            break
        require(files[mode+"-ethtool-before.txt"]==files[mode+"-ethtool-after.txt"]==
                plan["offload_snapshot_sha256"],"offloads")
        child=get(name+"/gate.json")
        verify_auth(child)
        require(files[name+"/gate.json"]==window["child_gate_sha256"]==get(name+"/result.json")["gate_sha256"]
                and child["session_id"]==name and child["plan"]==dict(plan,**spec,
                prior_window_sha256=previous,block_gate_sha256=files["gate.json"]), "chain")
        previous=files[name+"/manifest.json"]
        require(window["application_pass"] and window["manifest_sha256"]==previous,"window")
        folder=block/name
        r=admitted(folder,previous,MIB,MIB)
        require(r["peak_reads"]==1 and r["reads"]==49,"effective depth")
        output["rows"].append(dict(arm=mode,manifest_sha256=previous,first_ns=r["first_ns"],
            app_ns=r["app_ns"],MiB_s=r["MiB_s"],max_gap_ns=r["max_gap_ns"],longest=split(r),
            between_ns=r["max_between_ns"],long_count=r["count_ge_500ms"],
            worker_ms=r["worker"]["worker_ms"],busy_ns=r["system_wider"]["busy_ns"],tcp=r["tcp"]))
        if mode=="on":
            require(window["observer_reaped"] and "capture.bin" in files,"capture")
            info=window["capture"]["stopped"]
            output["instrument"]=dict(duration_ns=info["monotonic_ns"]-window["capture"]["ready"]["monotonic_ns"],
                raw_sha256=files["capture.bin"],drops=info["drop_count"],invalid=info["invalid"],
                counters=info["counters"],gro=plan["gro"])
            output["receiver"]=timeline(folder,previous,window["capture"],(block/"capture.bin").read_bytes())
    require((len(output["rows"])==3)==(result["status"]=="complete"),"completion")
    if result["status"]=="complete":
        output["perturbation"]=describe(output["rows"])
    return output


if __name__=="__main__":
    print(json.dumps(reduce(Path(sys.argv[1]).resolve(),sys.argv[2]),indent=2,sort_keys=True))
