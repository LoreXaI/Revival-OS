#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Additive H diagnostic and screening projection. No transport or physical actions."""
import argparse
from pathlib import Path
import re
import sys
import evidence

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
import reduce as r
from reduce import read, encode, require, sha, x
import plan
sys.path.pop(0)

CAP, SIZE = 8388608, 16777216
SIZES = (32,120)
COMPARE = "closure-h-compare"
REVERSE = COMPARE+"-reverse"
RETRY = COMPARE+"-retry"
SCREENS = (COMPARE,REVERSE,RETRY)
CLIENT = "05b8a3f871e5748a2a3dcba73cc3ec1e33255a3187922058f15aa4d20737821c"
RETRY_WRAPPER = "2af1456ece61c5a18d4d1832260d3e60ea4c0246804150c2c1d6bc78e6169f3b"
OBJECTS = "46f6ea6e6149dfcd0449440a81b9ccb4826cd2375eabeb279951e815c8a6bb5e"
PACKAGES = "b78a4f5bbcd7e4ad0f2197eca83de4624f757729ac3b3cf4cdcddc1c659113c3"
PROOF = "closure-h-proof-"
BUILD = {k:v for v,k in map(str.split,(HERE/"listener.sha256").read_text().splitlines())}
NATIVE = {k:v for v,k in map(str.split,(HERE/"probe.sha256").read_text().splitlines())}
ARTIFACTS = set("closure_h.py closure.py guard.py evidence.py listener.sha256 wire8.py matched.py isolate.py".split())


def plans():
    def row(kib, stage):
        return dict(arm=f"H{kib}" if kib else "O",tx=f"native{kib}" if kib else "stock",
                    provider="afalg",stage=stage,kib=kib,cap=CAP)
    result = {PROOF+str(k):[dict(row(k,"h-proof"),get_bytes=SIZE,offer=None)] for k in SIZES}
    result[COMPARE] = [dict(row(k,stage),offer=8,block=1,pair=None,comparison=None,seconds=60,observed=False)
                       for k,stage in ((0,"opening"),(32,"screen"),(120,"screen"),(0,"closing"))]
    result[REVERSE] = [result[COMPARE][j] for j in (0,2,1,3)]
    result[RETRY] = result[REVERSE]
    return result


def proof(case,batch,p):
    attempt = read(case/"attempt.json")
    config = read(case/"case.json")
    require(config == dict(p,sequence=1,kernel_notes_sha256=x.KERNEL,rx_usec=250,tx_usec=0),"configuration")
    row = dict(session_id=batch,run_id="r1",window_id="w1",pair_id=batch,stage=p["stage"],
               provider_requested=p["provider"],tx_profile=p["tx"],read_max_bytes=CAP,
               nfs_offer_Bps=0,native_batch_bytes=p["kib"]*1024)
    if attempt["status"] == "interrupted":
        return x.interrupted(case,row,1)
    neg, sess = read(case/"negotiate.json"), read(case/"session.json")
    require(neg["negotiated_read_write_trans"][0] == CAP and neg["dialect"] == "3.1.1"
            and neg["server_requires_signing"] and sess["ccm128"] == sess["cmac"] == 1, "SMB profile")
    record = read(case/"proof.json")
    wire = record["wire"]
    hist = x.geometry(CAP)
    require(attempt["status"] == "observed" and attempt["verified_bytes"] == wire["verified_bytes"] == SIZE
            and wire["direction"] == "nas-to-client" and wire["single_read_geometry_matches"] is True
            and wire["read_cap_bytes"] == CAP and wire["message_bytes_histogram"] == hist
            and wire["transform_overhead_bytes"] == 52 and record["worker_profile_verified"] is True
            and not set(hist).intersection(wire["client_message_bytes_histogram"])
            and not set(hist).intersection(wire["server_control_bytes_histogram"]), "GET coverage")
    log = case/"native.csv"
    require(sha(log.read_bytes()) == record["csv_sha256"] and log.read_bytes().endswith(b"\n"),"log")
    records = evidence.verify_get(log,p["kib"]*1024,[CAP,CAP])
    messages = [v for v in records if v["route"] == "marvell"]
    require(messages == record["data"] and len(records)-len(messages) == record["controls"],"TX receipt")
    start,end = attempt["client_start_ns"],attempt["client_end_ns"]
    require(attempt["start_ns"] <= start < end <= attempt["end_ns"],"client clocks")
    row.update(status="success",integrity=True,md_state="idle",nfs_bytes=0,smb_bytes=SIZE,smb_verified_bytes=SIZE,
               negotiated_read_bytes=CAP,read_actual_bytes=CAP,client_start_ns=start,client_end_ns=end,
               provider="cesa",provider_evidence="trace_and_wire",cesa_ops=len(messages),fallback_ops=0,
               tx_message_bytes_histogram=hist,explicit_copy_bytes=sum(v["gather_B"] for v in messages),
               scratch_peak_bytes=max(v["wipe_B"] for v in messages),native_messages=messages,
               control_records=record["controls"])
    return x.complete(row)


def sources_for(src,batch,schedule):
    require(read(src/"cleanup.json")["verified"] is True and not (src/"scope.private.json").exists(), "batch open")
    require(read(src/"run.json")["plan"] == schedule, "unplanned batch")
    common = read(src/"close-provenance.json")
    h = read(src/"h-provenance.json")
    require(common["proofs"] == r.PROOFS and common["production_reference"] == "automatic at 8 MiB / stock",
            "control provenance")
    require(h["build"] == BUILD and h["native"] == NATIVE and set(h["sha256"]) == ARTIFACTS
            and h["sha256"]["listener.sha256"] == sha((HERE/"listener.sha256").read_bytes())
            and h["sha256"]["evidence.py"] == sha((HERE/"evidence.py").read_bytes())
            and h["sha256"]["closure.py"] == common["sha256"]["closure.py"],"H prerequisites")
    require(len(h["proof_refs"]) == (2 if batch in SCREENS else 0), "diagnostic count")
    result = {f"proof-{i}":v for i,v in enumerate(r.PROOFS,1)}
    for names in (common["sha256"], h["sha256"], BUILD):
        result.update({"artifact-"+k:v for k,v in names.items()})
    result.update(NATIVE)
    for k,v in zip(SIZES,h["proof_refs"]):
        result[f"H{k}-proof"] = v
    if batch in (REVERSE, RETRY):
        link = read(src/"h-reverse.json")
        require(link["runner"] == h["sha256"]["closure_h.py"] and
                link["wrapper"] == "5d97d0e01e88800735bfccf2ff9c3a7ee135d7a82a3e746c4b3e464f89dd8409",
                "reverse runner")
        result["artifact-closure_h_reverse.py"] = link["wrapper"]
        result["h-reverse.json"] = sha((src/"h-reverse.json").read_bytes())
        result.update(link["forward"])
    if batch == RETRY:
        retry = read(src/"h-retry.json")
        require(retry["client"] == CLIENT and retry["runner"] == RETRY_WRAPPER
                and len(retry["loaded"]) == 82 and sha(encode(retry["loaded"]).rstrip()) == OBJECTS
                and sha(encode(retry["sha256"]).rstrip()) == PACKAGES
                and set(retry["prior"]) == {"interrupted","interrupted-cleanup","login","login-cleanup"},
                "client overlay provenance")
        result.update({"restore-"+k:v for k,v in (retry["prior"] | retry["sha256"]).items()})
        result.update({"artifact-smbclient":CLIENT, "artifact-closure_h_retry.py":RETRY_WRAPPER,
                       "loaded-map":OBJECTS, "h-retry.json":sha((src/"h-retry.json").read_bytes())})
    for name in ("run.json","cleanup.json","close-provenance.json","h-provenance.json"):
        result[name] = sha((src/name).read_bytes())
    return result


def metadata(batch, rows, sources, windows, tcp):
    m = x.metadata(batch, rows, sources, windows, tcp)
    diag = batch not in SCREENS
    m["clock"]["native_messages"] = "nas-monotonic"
    m.update(source_base=plan.BASE, planned_windows=len(plans()[batch]), timing_eligible=False,
             attribution="two_data_messages" if diag else "requested_profile_only",
             probes="TX and wire" if diag else "off",
             uncertainty="client brackets include protocol and observation; no cross-clock conversion" if diag
                         else ("unpaired O H120 H32 O screen; 100 ms file samples; 10 ms ticks"
                               if batch in (REVERSE, RETRY) else "unpaired O H32 H120 O screen; 100 ms file samples; 10 ms ticks"))
    if batch == RETRY:
        m.update(runtime=dict(client_sha256=CLIENT,overlay_objects=82,packages=6,
                              observations="local executable mappings during login and GET"),
                 probes="TX and READ off; local client loader check on")
    return m


def create(src,folder,batch):
    schedule = plans()[batch]
    sources = sources_for(src,batch,schedule)
    rows, tcp = [], []
    count = len(list(src.glob("case-*")))
    require(0 < count <= len(schedule),"case count")
    for i,p in enumerate(schedule[:count],1):
        case = src/f"case-{i:02d}"
        if batch not in SCREENS:
            row = proof(case,batch,p)
        else:
            missing = [k for k in r.BASIC if not (case/k).is_file()]
            if missing or ((case/"attempt.json").is_file() and read(case/"attempt.json")["status"]=="interrupted"):
                row = r.partial(case,batch,i,p,len(schedule),missing)
            else:
                row,sockets = r.timed(case,batch,i,p)
                tcp.extend(sockets)
        if batch == RETRY and (case/"client-runtime.json").is_file():
            observed = read(case/"client-runtime.json")
            points = observed["observations"]
            require(observed["expected"]==82 and len(points)<=2,"loader coverage")
            row["closure"]["loader"] = [dict(stage=s["stage"],verified=s["verified"],start_ns=s["start_ns"],
                                                **(x.take(s,"objects check_ns") if s["verified"] else {}))
                                         for s in points]
            sources[f"r{i}-client-runtime.json"] = sha((case/"client-runtime.json").read_bytes())
        rows.append(row)
        for name in (*r.BASIC,"native.csv","attempt.json","proof.json"):
            if (case/name).is_file():
                sources[f"r{i}-{name}"] = sha((case/name).read_bytes())
    windows,sockets = (b"".join(map(encode,data)) for data in (rows,tcp))
    manifest = metadata(batch,rows,sources,windows,sockets)
    validate(folder,manifest,windows,sockets)
    folder.mkdir(mode=0o700,parents=True,exist_ok=False)
    (folder/"windows.jsonl").write_bytes(windows)
    (folder/"tcp.jsonl").write_bytes(sockets)
    (folder/"manifest.json").write_bytes(encode(manifest))


def validate(folder,m,windows,tcp):
    batch, sources = m["batch_id"], m["source_sha256"]
    schedule = plans()[batch]
    rows = list(map(x.decode,windows.splitlines()))
    require(encode(m) == encode(metadata(batch,rows,sources,windows,tcp)), "manifest")
    require(all(re.fullmatch(r"[a-zA-Z0-9._-]+",k) and re.fullmatch(r"[a-f0-9]{64}",v)
                for k,v in sources.items()),"source names or hashes")
    require(all(sources["artifact-"+k] == v for k,v in BUILD.items())
            and all(sources[k] == v for k,v in NATIVE.items())
            and all(sources[f"proof-{i}"] == v for i,v in enumerate(r.PROOFS,1)), "gates")
    if batch in SCREENS:
        for k in SIZES:
            previous = folder.parent/(PROOF+str(k))
            prev, = load(previous)
            ref = read(previous/"manifest.json")["source_sha256"]
            require(prev["status"] == "success" and sources[f"H{k}-proof"] == ref["r1-proof.json"],"proof link")
        if batch in (REVERSE, RETRY):
            forward = folder.parent/COMPARE
            primary = load(forward)
            source = read(forward/"manifest.json")["source_sha256"]
            require(len(primary) == 4 and all(v["status"]=="success" for v in primary),"incomplete primary")
            for key in ("run.json","cleanup.json","close-provenance.json","h-provenance.json"):
                require(sources["forward-"+key]==source[key], "forward provenance")
            for i in range(1,5):
                require(sources[f"forward-r{i}"]==source[f"r{i}-phases.jsonl"],"forward receipt")
            if rows[0].get("start_ns") is not None:
                require(primary[-1]["end_ns"] <= rows[0]["start_ns"],"forward overlap")
        if batch == RETRY:
            stopped, = load(folder.parent/REVERSE)
            require(stopped["status"]=="interrupted" and stopped["attempt_sha256"]==sources["restore-interrupted"]
                    and sources["artifact-smbclient"]==CLIENT and sources["artifact-closure_h_retry.py"]==RETRY_WRAPPER
                    and sources["loaded-map"]==OBJECTS,"prior interruption and runtime")
            for row in rows:
                points = row["closure"].get("loader",[])
                require(all(s["stage"] in ("login","get") and type(s["verified"]) is bool and x.uint(s["start_ns"])
                            for s in points),"runtime marker")
                if row["status"]!="interrupted":
                    require([s["stage"] for s in points]==["login","get"]
                            and all(s["verified"] and s["objects"]==82 and s["start_ns"]<=s["check_ns"] for s in points)
                            and points[0]["check_ns"] <= row["start_ns"] <= points[1]["start_ns"]
                            and points[1]["check_ns"] <= row["end_ns"],"runtime mapping")
        r.validate_plan(batch,rows,list(map(x.decode,tcp.splitlines())),sources,schedule)
        return rows
    row, = rows
    p, = schedule
    b = p["kib"]*1024
    require(not tcp and row["session_id"]==batch and row["tx_profile"]==p["tx"] and row["native_batch_bytes"]==b
            and set(row["missing_reason"])=={k for k,v in row.items() if v is None},"identity")
    if row["status"] == "interrupted":
        require(row["integrity"] is row["smb_bytes"] is None
                and row["attempt_sha256"] == sources["r1-attempt.json"],"interruption")
        return rows
    require(row["status"]=="success" and row["integrity"] is True and row["provider"]=="cesa"
            and row["smb_bytes"]==row["smb_verified_bytes"]==SIZE and row["cesa_ops"]==len(row["native_messages"])==2
            and row["fallback_ops"]==0 and row["negotiated_read_bytes"]==row["read_actual_bytes"]==CAP
            and row["explicit_copy_bytes"]==2*(CAP+80) and row["scratch_peak_bytes"]==b+32
            and row["tx_message_bytes_histogram"]==x.geometry(CAP),"diagnostic")
    for v in row["native_messages"]:
        require(set(v)==set(evidence.FIELDS) and v["route"]=="marvell" and v["batch_B"]==b
                and v["message_B"]==CAP+80 and v["start_ns"]>0 and v["wall_ns"]>0, "data message")
        evidence.verify_lots(v,True)
    return rows


def load(folder):
    return validate(folder,read(folder/"manifest.json"),(folder/"windows.jsonl").read_bytes(),
                    (folder/"tcp.jsonl").read_bytes())


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder",type=Path)
    parser.add_argument("--source",type=Path)
    parser.add_argument("--create",choices=plans())
    args=parser.parse_args()
    require(bool(args.create)==bool(args.source),"specify both --create and --source")
    if args.create:
        create(args.source,args.folder,args.create)
    print([row["status"] for row in load(args.folder)])
