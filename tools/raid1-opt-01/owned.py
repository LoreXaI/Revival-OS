#!/usr/bin/env python3
"""Replay the second veto using the custody clock and separate admission evidence."""
import argparse
import json
from pathlib import Path

from custody import idle, verify
from mixed import need
from settling import PLAN

PARENT = "bdfaa0dfabfa67059a140a95574f5ab66eb48ebbc0cf140f0cb9b5114385d358"
CHILD = "3539a2d230ad209ac686c343bc2c612b210733b5efe6ca8f23db7ce8e07df598"
ORDER = "ARMED GO ACK READY GUARD CANCEL RELEASE FINAL".split()


def read(root, key):
    return json.loads((root / (key + ".json")).read_bytes())


def collect(root):
    child = root / (root.name + "-smb")
    counts = [verify(root, PARENT), verify(child, CHILD)]
    gate = read(root, "gate")
    need(gate["a_freeze_sha256"] == PLAN and gate["id"] == "raid1-opt-01-mixed96-02", "plan")
    raw = (root / "events").read_bytes()
    pc = (root / "events.pc").read_bytes().splitlines(keepends=True)
    need(raw == b"".join(s.split(b" ", 1)[1] for s in pc), "event mirror")
    ctrl = read(root, "controller")
    need(ctrl["measurement"] is None and not ctrl["valid"] and ctrl["stop_reasons"] == ["GUARD"]
         and ctrl["status"] == 0 and ctrl["final"] == "cancelled_verified", "controller")
    app = read(child, "result")
    need(app["phase"] == "admission" and not app["listener_verified"] and not app["fit_allowed"],
         "unexpected application exposure")
    first = read(child, "before-f0")["protection"]
    edge = read(child, "before-edge")["storage_detail"]
    last = edge["protection"]
    need(first["current"] and not first["pending"] and last["current"] and
         first["mode"] == last["mode"] == last["receipt_mode"] == "normal", "snapshots")
    edges = []
    for row in idle(root, "before") + idle(root, "after"):
        need(row["boot_sha256"] == gate["plan"]["identity"], "same boot")
        edges.append(dict(uptime_s=[row["uptime"], row["uptime_end"]], storage_irq=row["irq"]["storage"],
                          array_stat=row["array_stat"], members=[x["stat"] for x in row["members"]]))
    return dict(manifests=[PARENT, CHILD], counts=counts, state=read(root, "result"),
                plan_sha256=PLAN, edges=edges, event_log=raw.decode("ascii"),
                hooks=(root / "hooks.log").read_text().splitlines(), phase=app["phase"],
                before_id=first["evaluated_generation"], edge_cs=edge["uptime_cs"],
                edge_protection={k: last[k] for k in ("receipt_id", "generation", "history_id",
                                                      "input_at", "evaluated_at", "receipt_at")})


def reduce(data):
    state = data["state"]
    need(data["manifests"] == [PARENT, CHILD] and data["plan_sha256"] == PLAN and
         data["counts"] == [19, 6] and data["phase"] == "admission", "provenance")
    need(state["state"] == "released" and state["remote_cleanup_verified"] and
         state["native_release_verified"] and not state["timing_eligible"], "return")
    hooks = data["hooks"]
    need(hooks.count("post idle") == 2 and hooks.count("owned storage-gate-token") == 1, "hooks")
    rows = [r.split() for r in data["event_log"].splitlines()]
    need([r[0] for r in rows] == ORDER and rows[-1][2:] == ["cancelled_verified"], "sequence")
    t = {name: int(at) for name, at, *_ in rows}
    need(list(t.values()) == sorted(t.values()) and t["READY"] - t["ACK"] >= 35000, "clock")
    p = data["edge_protection"]
    need(p["generation"] == p["history_id"] == p["receipt_id"] > data["before_id"], "generation")
    start, end = data["edge_cs"]
    need(t["CANCEL"] < start * 10 <= end * 10 < t["RELEASE"], "child timing")
    _, a, b, _ = data["edges"]
    need(a["uptime_s"][1] < t["ARMED"]/1000 < t["FINAL"]/1000 < b["uptime_s"][0], "bounds")
    need(all(row["array_stat"][:8] == a["array_stat"][:8] for row in data["edges"]), "array")
    delta = [[v-u for u, v in zip(x, y, strict=True)] for x, y in zip(a["members"], b["members"], strict=True)]
    return dict(go_ack_ms=t["ACK"]-t["GO"], ack_ready_ms=t["READY"]-t["ACK"],
                ready_guard_ms=t["GUARD"]-t["READY"], cancel_release_ms=t["RELEASE"]-t["CANCEL"],
                guard_to_edge_ms=start*10-t["GUARD"], generation_id_delta=p["generation"]-data["before_id"],
                storage_irq=b["storage_irq"]-a["storage_irq"],
                members=[dict(read_ops=x[0], read_sectors=x[2], write_sectors=x[6]) for x in delta],
                timing_eligible=False)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("source", type=Path)
    path = cli.parse_args().source
    data = collect(path) if path.is_dir() else json.loads(path.read_bytes())["data"]
    print(json.dumps(dict(data=data, result=reduce(data)), indent=2, sort_keys=True))
