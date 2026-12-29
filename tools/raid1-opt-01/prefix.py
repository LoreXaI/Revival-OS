#!/usr/bin/env python3
"""Separate PC cancellation from the later MD veto in the fourth mixed attempt."""
import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path

from custody import idle, verify
from mixed import need
from owned import ORDER, read
from settling import PLAN

PARENT = "293c5add68d5ee6d391429b166891ebc99a198277719dfcf918bf05e2a0cc539"
CHILD = "eaec20ba10449c2421271cdc300869794841c0abdd42bc1a3b486f5e354dc28d"
CLOSE = "947c3e1945a13b5e632aa5123e41238db93cae5ea3eccc7a3a50049062de2a69"
MIB = 1 << 20


def collect(root):
    child = root / (root.name + "-smb")
    counts = [verify(root, PARENT), verify(child, CHILD)]
    gate = read(root, "gate")
    need(gate["a_freeze_sha256"] == PLAN and gate["id"] == "raid1-opt-01-mixed96-04", "freeze")
    for row in idle(root, "before") + idle(root, "after"):
        need(row["boot_sha256"] == gate["plan"]["identity"], "boot")
    app = read(child, "result")
    ctrl = read(root, "controller")
    need(not app["fit_allowed"] and app["phase"] == "window" and app["status"] == "interrupted"
         and not app["postflight_verified"] and not ctrl["valid"] and ctrl["measurement"] is None
         and ctrl["stop_reasons"] == ["GUARD"], "unexpected complete measurement")
    need("owned storage-gate-bits" in (root / "hooks.log").read_text().splitlines(), "hook")
    pc = (root / "events.pc").read_text().splitlines(keepends=True)
    need("".join(line.split(" ", 1)[1] for line in pc) == (root / "events").read_text()
         and pc[-1].endswith(" cancelled_verified\n"), "event mirror")
    with (child / "get-prefix.csv").open(newline="") as src:
        trace = list(csv.DictReader(src))
    clocks = read(child, "guard-clocks")
    need(clocks["clock"] == "host-monotonic-ns" and clocks["workload_B"] == 49*MIB, "clock")
    roles = clocks["roles"]
    origin = min(r["first_ns"] for r in roles.values())
    rpc = read(child, "client-before-active96")
    close = (root.parent / "mixed96-04-close-passive.json").read_bytes()
    need(sha256(close).hexdigest() == CLOSE, "closure pin")
    end = json.loads(close)
    need(end["same_boot_and_notes"], "release identity")
    fields = end["fields"].copy()
    fields.pop("uptime")
    reap = read(child, "listener-reap")
    need(reap["reason"] == "channel_eof" and reap["kill"] == 0 and
         reap["close_ns"] <= reap["reaped_ns"] < reap["deadline_ns"], "listener")
    events = [[name, int(at)-origin, int(ms)] for at, name, ms, *_ in map(str.split, pc)]
    return dict(pins=[PARENT, CHILD, CLOSE], counts=counts, state=read(root, "result"),
                plan_sha256=PLAN, events=events, after=fields, history=end["history_near_veto"],
                timeout_ns=int(gate["plan"]["application_end_s"]*1e9),
                abort_ns={k: v["abort_ns"]-origin for k, v in roles.items()},
                rpc_ns=[rpc[k]-origin for k in ("begin_ns", "end_ns")],
                proxy_ns=read(child, "client-proxy-faults")["proxy"]["monotonic_ns"]-origin,
                trace=[[r["event"], int(r["end_ns"])-origin,
                        *[int(r[k]) for k in ("seq", "offset", "length", "result", "file_bytes", "status")]]
                       for r in trace])


def reduce(data):
    need(data["pins"] == [PARENT, CHILD, CLOSE] and data["counts"] == [19, 34]
         and data["plan_sha256"] == PLAN, "archive")
    state = data["state"]
    need(state["remote_cleanup_verified"] and state["native_release_verified"] and
         not state["listener_release_verified"] and not state["timing_eligible"], "scope")
    f = data["after"]
    need(f["socket1445"] == "0 0 0" and f["array_UU"] == "1" and f["sync_action"] == "idle"
         and f["sync_completed"] == "none" and all(f[k] == "0" for k in
         ("forced_shutdown", "errors_count", "degraded", "mismatch_cnt")) and all(f[k] == "absent"
         for k in ("listener_work", "listener_proof", "listener_data", "md", "irq", "health")), "return")
    events = data["events"]
    need([v[0] for v in events] == ORDER and all(x[1] < y[1] and x[2] <= y[2]
         for x, y in zip(events, events[1:])), "custody")
    trace = data["trace"]
    need([r[0] for r in trace] == ["begin"] + ["eligible", "submit", "recv", "sink"]*12 +
         ["eligible", "submit"] and trace[0][4] == 49*MIB, "sequence")
    need(all(x[1] <= y[1] for x, y in zip(trace, trace[1:])) and all(not x[7] for x in trace), "order")
    for i, sub in enumerate(trace[2::4]):
        need(sub[2:5] == [i+1, i*MIB, MIB], "submit")
    for i, (recv, sink) in enumerate(zip(trace[3::4], trace[4::4], strict=True)):
        need(recv[2:6] == [i+1, i*MIB, MIB, MIB] and
             sink[3:7] == [i*MIB, MIB, MIB, (i+1)*MIB], "delivery")
    limit, start = data["timeout_ns"], trace[0][1]
    abort = list(data["abort_ns"].values())
    guard = events[4][1]
    a, b = data["rpc_ns"]
    need(0 < a < b < start and trace[-1][1] < limit == 17500000000 and
         limit <= min(abort) <= max(abort) <= data["proxy_ns"] < guard, "deadline")
    return dict(setup_ns=start, rpc_ns=b-a, remaining_at_begin_ns=limit-start,
                delivered_bytes=trace[-3][6], begin_to_sink12_ns=trace[-3][1]-start,
                guard_after_first_abort_ns=guard-min(abort), timing_eligible=False)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("source", type=Path)
    path = cli.parse_args().source
    data = collect(path) if path.is_dir() else json.loads(path.read_bytes())["data"]
    print(json.dumps(dict(data=data, result=reduce(data)), sort_keys=True, indent=2))
