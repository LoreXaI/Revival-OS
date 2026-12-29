#!/usr/bin/env python3
"""Replay the complete mixed transfer separately from failed outer postflight."""
import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path

from custody import idle, timeline, verify
from mixed import MIB, ZERO, need, pair, service
from owned import read
from settling import PLAN

PARENT = "00346c10f3c41647dfe787944248f16212183a117c519934b38cf687bc499b54"
CHILD = "ec05aa07c26317971811f13f430781e55207cf964f526363ed09a27f549b5c30"
CLOSE = "e87d11029413dea992fe881f37304642287125f2d6c7bf4f91e43dd345924d12"
PROOF = "9cd9cb7cddcfe31291ee2bfa9fa510e5454f8e98041e59d975e09fe72d1943a1"
SIZE = 49 * MIB


def pinned(path, pin):
    raw = path.read_bytes()
    need(sha256(raw).hexdigest() == pin, "external receipt")
    return json.loads(raw)


def collect(root):
    child = root / (root.name + "-smb")
    counts = [verify(root, PARENT), verify(child, CHILD)]
    status = read(root, "result")
    app = read(child, "result")
    need(read(root, "gate")["a_freeze_sha256"] == PLAN and status["native_release_verified"] and
         status["remote_cleanup_verified"] and not status["functional_eligible"] and
         not status["timing_eligible"] and not status["listener_release_verified"], "outer veto")
    need(app["status"] == "interrupted" and app["phase"] == "listener-closure" and
         not app["postflight_verified"] and app["guards_verified"] and app["preflight_verified"],
         "postflight")
    folder = root.parent / "mixed96-05-diagnostic"
    proof = pinned(folder / "payload-proof.json", PROOF)
    payload = folder / "get-01.payload"
    need(proof["verified"] and proof["source_fd_attested"] and proof["source_retired"] and
         not proof["measurement_eligible"] and proof["sha256"] == proof["expected_sha256"] == ZERO
         and payload.stat().st_size == proof["bytes"] == SIZE, "size or FD")
    with payload.open("rb") as file:
        need(sha256(file.read()).hexdigest() == ZERO, "content")
    close = pinned(root.parent / "mixed96-05-close-passive.json", CLOSE)
    need(close["same_boot_and_notes"], "release identity")
    fields = close["fields"].copy()
    fields.pop("uptime")
    need(read(child,"listener-reap")["reason"] == "complete" and
         read(child,"listener-cleanup")["channel"]["verified"] and
         read(child,"listener-release-transport")["status"] == "interrupted", "listener")
    trace = child / "get.csv"
    with trace.open(newline="") as src:
        rows = list(csv.DictReader(src))
    need([r["event"] for r in rows] == ["begin"] + ["eligible", "submit", "recv", "sink"]*49 + ["end"],
         "complete Direct120")
    start = int(rows[0]["start_ns"])
    end = int(rows[-1]["end_ns"])
    prev = start
    for r in rows:
        need(prev <= int(r["start_ns"]) <= int(r["end_ns"]) and int(r["status"]) == 0, "time or status")
        prev = int(r["end_ns"])
    need(int(rows[-1]["result"]) == SIZE, "END")
    delivered = []
    for i in range(49):
        eligible, submit, recv, sink = rows[1+4*i:5+4*i]
        for r in (eligible, submit, recv):
            need(int(r["cipher_id"]) == 1 and int(r["max_read"]) == MIB, "negotiation")
        for r in (submit, recv, sink):
            need(int(r["offset"]) == i*MIB and int(r["length"]) == MIB, "contiguous")
        need(int(submit["seq"]) == int(recv["seq"]) == i+1 and int(recv["result"]) == MIB
             and int(sink["result"]) == MIB and int(sink["file_bytes"]) == (i+1)*MIB, "delivery")
        delivered.append(int(sink["end_ns"])-start)
    wire = read(child,"wire")
    need(wire["negotiation"]["dialect"] == "3.1.1" and sum(
        x[1] == "transform" and x[2] == MIB+80
        for x in wire["lanes"]["server_to_client"]["frames"]) == 49, "SMB3 transforms")
    worker = read(child, "worker")
    a,b = worker["boundaries"]
    need(worker["verified"] and worker["period_hz"] == 100 and a["worker"] == b["worker"]
         and a["end_ns"] <= start < end <= b["start_ns"], "worker")
    tcp = read(child, "endpoint-pair")
    x,y = [r["nas"]["tcp"] for r in tcp["rows"]]
    need(tcp["status"] == "complete" and x["cookie"] == y["cookie"], "one socket")
    counters = {k:y[k]-x[k] for k in ("bytes_retrans","total_retrans","dsack_dups","total_rto","data_segs_out")}
    data = dict(trace_sha256=sha256(trace.read_bytes()).hexdigest(), elapsed_ns=end-start, delivered_ns=delivered,
                worker_ticks=[r["user_ticks"]+r["system_ticks"] for r in (a,b)], tcp_nas_delta=counters)
    transport = read(child, "transport")
    budget = read(child, "application-budget")
    need(read(child, "guard-clocks")["verified"] and transport["status"] == "transport-complete" and
         budget["first_ns"] < start < end < transport["end_ns"] < budget["application_end_ns"], "coverage")
    coverage = read(child, "coverage")
    for role in ("health","irq"):
        samples = transport["events"][role]["samples"]
        need(coverage[role]["post_sample"] and samples[0]["host_reply_ns"] < start < end <
             samples[-1]["host_send_ns"], "reader bracket")
    edges = {}
    frames = idle(root, "before")
    for side in ("before","client-before","client-after"):
        record = read(child,side+"-active96")
        line = (child/(side+"-active96.jsonl")).read_bytes()
        f = json.loads(line)
        need(f == record["frame"] and sha256(line).hexdigest() == record["raw_sha256"], "raw sample")
        need(f["sync_action"] == "check" and f["coherent"] and f["guard_verified"] and
             f["test_smb_connections"] == int(side.startswith("client-")) and f["smb_nfs_connections"] == [0,0]
             and f["mismatch_cnt"] == f["degraded"] == f["forced_shutdown"] == f["ext4_errors"] == 0, "MD")
        frames.append(f)
        edges[side] = dict(members=[m["stat"] for m in f["members"]],
                           pc_ns=[record[k]-start for k in ("begin_ns","end_ns")],
                           **{k:f[k] for k in ("uptime","uptime_end","done_kib","cpu","irq","array_stat")})
    frames.extend(idle(root, "after"))
    def identity(f):
        return f["boot_sha256"], f["array_diskseq"], [m["diskseq"] for m in f["members"]]
    need(all(identity(a) == identity(b) and a["uptime_end"] <= b["uptime"]
             for a,b in zip(frames, frames[1:])), "same array")
    post = read(child, "after-f0")
    protection = post["protection"]
    need(protection["current"] and not protection["pending"] and not protection["overflow"] and
         protection["mode"] == "normal" and protection["thermal_sensor"] == "ok", "post protection")
    writes = [[f["array_stat"][6], *[m["stat"][6] for m in f["members"]]] for f in frames]
    return dict(write_sectors=writes, pins=[PARENT,CHILD,PROOF,CLOSE], counts=counts, state=status, plan_sha256=PLAN,
                transfer=data, edges=edges, coverage=coverage, custody_ms=timeline(root), after=fields,
                post_pic=post["profile"]["thermal"]["cached_pic_read"], digest=ZERO,
                application_ns=[t-budget["first_ns"] for t in (start,end,transport["end_ns"])])


def reduce(data):
    need(data["pins"] == [PARENT,CHILD,PROOF,CLOSE] and data["counts"] == [19,42] and
         data["plan_sha256"] == PLAN and data["digest"] == ZERO, "provenance")
    need(data["post_pic"] == "unknown" and not data["state"]["timing_eligible"] and
         not data["state"]["functional_eligible"], "postflight exclusion")
    f = data["after"]
    need(f["socket1445"] == "0 0 0" and f["array_UU"] == "1" and f["sync_action"] == "idle"
         and f["sync_completed"] == "none" and all(f[k] == "0" for k in
         ("forced_shutdown","errors_count","degraded","mismatch_cnt")) and all(f[k] == "absent"
         for k in ("listener_work","listener_proof","listener_data","md","irq","health")), "return")
    x,y,z = [data["edges"][k] for k in ("before","client-before","client-after")]
    sample = data["transfer"]
    need(x["pc_ns"][1] < y["pc_ns"][0] < y["pc_ns"][1] <= 0 < sample["elapsed_ns"] <= z["pc_ns"][0],
         "GET bracket")
    need(data["write_sectors"] == [[48,78,78]]*5 + [[48,82,82]]*2, "write counters")
    return dict(application=service(sample), preparation=pair(x,y), enclosing=pair(y,z),
                timing_eligible=False, diagnostic_only=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("source",type=Path)
    opt = cli.parse_args().source
    data = collect(opt) if opt.is_dir() else json.loads(opt.read_bytes())["data"]
    print(json.dumps(dict(data=data, result=reduce(data)), sort_keys=True, indent=2))
