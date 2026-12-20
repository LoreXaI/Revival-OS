"""Reconcile local QK-01 acquisitions and simulated completions without re-expanding MD."""
import hashlib
import json
from pathlib import Path
import sys


def require(ok, label):
    if not ok:
        raise ValueError(label)


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def read(path):
    require(path.with_suffix(".sha256").read_text() == digest(path)+"  "+path.name+"\n", path.name)
    return json.loads(path.read_bytes())


def inspect(directory, root):
    d = directory/"pair"
    compare = read(d/"comparison.json")
    require(compare["equal_invariants"] and compare["paired"] and not compare["differences"]
            and not compare["temporal_validation"], "unpaired or divergent QK runs")
    runs = []
    for i in [1, 2]:
        run = d/f"r{i}"
        p, pred = read(run/"packet.json"), read(run/"prediction.json")
        raw, lab = read(run/"capture.json"), read(run/"inputs.json")
        data = p["guest"]
        require(data["guest"]["closed"] and data["guest"]["inputs_unchanged"], "guest cleanup")
        events = data["events"]
        m = pred["storage"]
        require(data == raw["guest"] and p["run"] == raw["run"], "capture changed")
        require(data["guest"]["sha256"]["root"] == lab["sha256"]["root"] == root, "root")
        require(pred["input_sha256"] == p["digest"] == compare["input_sha256"][i-1], "replay")
        require(not p["run"]["fit_allowed"] and p["run"]["replica"] == i, "scope")
        require(m["clock"] == "virtual" and pred["cost_origin"] == "synthetic_unfitted", "origin")
        require(pred["functional"]["integrity"] and pred["functional"]["released"], "functional")
        require(all(e["status"] == "ok" and e["submit"] <= e["complete"] for e in events), "events")
        require(len(set(e["id"] for e in events)) == len(events) == m["offered"] == m["completed"]
                and not m["residual"] and not m["dropped"], "conservation")
        require(data["storage"]["check"]["mismatch"] == data["storage"]["check"]["degraded"] == 0,
                "MD failure")
        jobs = {j["id"]:j for j in data["services"]}
        require(set(jobs) == {"pre","post","free","limit","smb","nfs"}
                and all(j["verified"] for j in jobs.values()), "service failure")
        require({e["member"] for e in events} == set(m["by_member"]) == {"sdb", "sdc"}, "members")
        for member in ("sdb", "sdc"):
            rows = [e for e in events if e["member"] == member]
            account = m["by_member"][member]
            require(len(rows) == account["requests"]
                    and sum(e["sectors"]*512 for e in rows) == account["bytes"]
                    and sum(e["op"] == "flush" for e in rows) == account["flushes"]
                    and sum(e["fua"] for e in rows) == account["fua"], member)
        runs.append(dict(source=p["run"], files={f.name:digest(f) for f in sorted(run.glob("*.json"))},
                         guest=dict(root=root, check=data["storage"]["check"], requests=len(events),
                                    verified=sorted(jobs), inputs_unchanged=data["guest"]["inputs_unchanged"],
                                    closed=data["guest"]["closed"]),
                         simulation=dict(cost_origin=pred["cost_origin"], by_member=m["by_member"],
                                         completed=m["completed"], residual=m["residual"],
                                         dropped=m["dropped"], trace_sha256=m["trace_sha256"])))
    return dict(paired=True, fit_allowed=False, temporal_validation=False, runs=runs,
                comparison_sha256=digest(d/"comparison.json"))


if __name__ == "__main__":
    print(json.dumps(inspect(Path(sys.argv[1]), sys.argv[2]), indent=2, sort_keys=True))
