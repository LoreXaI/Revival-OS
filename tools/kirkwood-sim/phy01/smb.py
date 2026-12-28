# SPDX-License-Identifier: GPL-3.0-or-later
"""PHY-01: no substitution of missing arms, matched 49 MiB GET only."""
import json
from hashlib import sha256
from pathlib import Path
from statistics import median
from qk01.eth06.f6_smb.physical92 import admitted, MIB, ZERO, ORDER
from .transfer import PRIOR, PUBLIC, read
from .tx import require
from .period import analyze


REVERSE = ["b1", "a8", "a2", "b2"]
RESUME = "5335aa8197c0d8933af6219d8594b1883168211cd5d8abbcc09392abb403d3ca"
INVERSE_GATE = "b4659968f2552ee87148b07d7047f0d1fd6bd20de936f9bb19e732ebb0fafcb8"


def contrast(rows, *, inverse=False):
    wanted = REVERSE if inverse else ORDER
    require([r["slot"] for r in rows]==wanted and
            len({r["trace_sha256"] for r in rows})==4,"incomplete sequence")
    for r,size in zip(rows,([1,8,8,1] if inverse else [8,1,1,8]),strict=True):
        require(r["cap_B"]==r["window_B"]==size*MIB and r["peak_reads"]==1 and
                len(r["delivery_ns"])==(49 if size==1 else 7),"effective depth")
    pairs=[]
    indices = ((1,0),(2,3)) if inverse else ((0,1),(3,2))
    for i,j in indices:
        a,b = rows[i],rows[j]
        ratio=b["MiB_s"]/a["MiB_s"]
        pairs.append(dict(slots=[a["slot"],b["slot"]],ratio=ratio,rate_pass=ratio>=.95,
            earlier=b["first_ns"]<a["first_ns"],max_lower=b["max_gap_ns"]<a["max_gap_ns"],
            no_long_gap=b["count_ge_500ms"]==0,
            max_relative=b["max_gap_ns"]/a["max_gap_ns"]-1,
            duration_delta_ns=b["app_ns"]-a["app_ns"],
            worker_delta_ms=b["worker"]["worker_ms"]-a["worker"]["worker_ms"],
            wider_delta_ns=b["system_wider"]["busy_ns"]-a["system_wider"]["busy_ns"],
            median_8MiB_delta_ns=median(b["common_8MiB"]["full_ns"])-median(a["common_8MiB"]["full_ns"])))
    return pairs


def split(row):
    """Partition each gap at the proxy on one host. No inferred NAS time."""
    previous = [0] + row["delivery_ns"][:-1]
    events = []
    for i, (start, submit, recv, sink, wait, drain, tail) in enumerate(zip(
            previous, row["submit_ns"], row["recv_ns"], row["delivery_ns"],
            row["proxy"]["submit_to_header_ns"], row["proxy"]["header_to_drain_ns"],
            row["proxy"]["drain_to_recv_ns"], strict=True), 1):
        times = [submit-start, wait, drain, tail, sink-recv]
        require(min(times)>=0 and sum(times)==sink-start, "proxy coverage")
        events.append(dict(read=i, gap_ns=sink-start, before_submit_ns=times[0],
                           to_header_ns=wait, drain_ns=drain, to_recv_ns=tail, to_sink_ns=times[-1]))
    longest = max(events, key=lambda x:x["gap_ns"])
    require(longest["gap_ns"]==row["max_gap_ns"],"gap coverage")
    return longest


def derived(rows):
    cfg = read(PUBLIC/"prior.json", PRIOR)["gaps"]
    family = 2*len(cfg["thresholds_ms"])*len(cfg["control_periods"])
    tests = []
    for row in rows:
        edges = [0]+row["delivery_ns"]
        gaps = [b-a for a,b in zip(edges,edges[1:])]
        item = dict(slot=row["slot"], longest=split(row),
                    worker_ms_per_MiB=row["worker"]["worker_ms"]/49,
                    wider_busy_ms_per_MiB=row["system_wider"]["busy_ns"]/49e6)
        if row["cap_B"]==MIB:
            item.update(family=family, recurrence=analyze(gaps,cfg,family))
        tests.append(item)
    return tests


def replay(root,pin, *, inverse=False):
    prior = RESUME if inverse else PRIOR
    order = REVERSE if inverse else ORDER
    sizes = [1,8,8,1] if inverse else [8,1,1,8]
    index=read(root/"manifest.json",pin)
    require(all(not path.is_symlink() for path in root.rglob("*")), "archive symlink")
    require(set(index)=={str(path.relative_to(root)) for path in root.rglob("*")
                         if path.is_file() and path!=root/"manifest.json"}, "inventory")
    for name,h in index.items():
        path=root/name
        require(not path.is_symlink() and path.resolve().is_relative_to(root) and
                sha256(path.read_bytes()).hexdigest()==h,"seal")
    gate=read(root/"gate.json",index["gate.json"])
    require(gate["session_id"]==root.name and gate["a_freeze_sha256"]==prior and
            all(gate[k] is True for k in ("authorization","authorizes_load","bench_stop_confirmed")),"gate")
    plan=gate["plan"]
    if inverse:
        require(index["gate.json"] == INVERSE_GATE and plan["required_freeze_sha256"] == prior
                and plan["inverse_order"] == order, "inverse gate")
    require(plan["network"]=="GE0-R8000-Ryzen" and not plan["dashboard"] and
            not plan["server_traces"] and plan["one_attempt"] and plan["stop_on_veto"] and
            [r["mode"] for r in plan["rows"]]==order,"isolated order")
    identity=json.loads((PUBLIC/"identity.json").read_bytes())
    require(plan["security"]=="SMB3.11 CCM mandatory" and plan["fixture_sha256"]==ZERO and
            not plan["fit_allowed"] and not plan["storage_io_allowed"] and
            plan["kernel_notes_sha256"]==identity["kernel_notes_sha256"] and
            plan["p1_sha256"]==identity["p1_image_sha256"],"profile")
    result=read(root/"result.json",index["result.json"])
    require(result["id"]==root.name and result["boot_sha256"]==plan["boot_sha256"],"boot")
    rows=[]
    previous=None
    stop=None
    require(0<len(result["windows"])<=4, "window count")
    for i,w in enumerate(result["windows"]):
        spec=plan["rows"][i]
        name=w["id"]
        require(name==spec["id"] and Path(name).name==name and w["mode"]==spec["mode"]==order[i],"attempt")
        require(name==root.name+"-"+w["mode"] and spec["cap"]==sizes[i]*MIB and
                spec["argv_tail"]==["-b",str(spec["cap"])],"slot")
        folder=root/name
        inner=read(folder/"gate.json",index[name+"/gate.json"])
        require(inner["plan"]==dict(plan,**spec,prior_window_sha256=previous,block_gate_sha256=index["gate.json"])
                and inner["session_id"]==name and inner["a_freeze_sha256"]==prior,"chain")
        require(spec["qd"]==spec["gets"]==1 and spec["bytes"]==49*MIB and
                spec["arm"]=="D" and spec["variant"]=="Direct120","variant")
        previous=index[name+"/manifest.json"]
        require(previous==w["manifest_sha256"],"inner seal")
        files=read(folder/"manifest.json",previous)
        require(files=={p[len(name)+1:]:h for p,h in index.items() if p.startswith(name+"/")
                        and p!=name+"/manifest.json"}, "inner coverage")
        report=read(folder/"result.json",files["result.json"])
        require(report["gate_sha256"]==w["gate_sha256"]==files["gate.json"] and
                report["session_id"]==name and report["status"]==w["status"] and
                report["phase"]==w["phase"] and all(inner[k] is True for k in
                ("authorization","authorizes_load","bench_stop_confirmed")), "inner report")
        if w["status"]!="pass":
            require(i+1==len(result["windows"]),"continued past veto")
            stop=dict(slot=w["mode"],seal=previous,phase=report["phase"])
            break
        r=admitted(folder,previous,spec["cap"],spec["cap"])
        rows.append(dict(r,slot=order[i],manifest_sha256=previous))
    complete=len(rows)==4
    require(complete==(result["status"]=="complete"),"completion")
    return dict(schema="phy01-smb-inverse-1" if inverse else "phy01-smb-1",source_sha256=pin,artifacts=len(index),fit_allowed=False,
                prior=prior,rows=rows,stop=stop,details=derived(rows),paired=contrast(rows,inverse=inverse) if complete else None)


if __name__=="__main__":
    import sys
    print(json.dumps(replay(Path(sys.argv[1]).resolve(),sys.argv[2],inverse=sys.argv[3:]==["--inverse"]),sort_keys=True,indent=2))
