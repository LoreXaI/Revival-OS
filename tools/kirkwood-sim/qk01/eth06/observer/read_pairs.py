"""Descriptive replay of client READ callbacks. No model fitting or score."""
import hashlib
import json
from pathlib import Path
from statistics import median
import sys


def require(ok, label):
    if not ok:
        raise ValueError(label)


def gaps(t):
    return [b - a for a, b in zip([0] + t, t)]


def one(row):
    # File order is stable. Callback order can differ from file order.
    sub, recv, sink = (row[k] for k in ("submit", "recv", "sink"))
    require(all(len(s) == 7 for s in (sub, recv, sink)), "incomplete READ")
    require(min(gaps(sub) + gaps(sink) + gaps(sorted(recv))) > 0, "clock")
    require(all(a < b < c for a, b, c in zip(sub, recv, sink)), "READ lifetime")
    require(row["eligible"] == 7 and row["blocked"] == 0 and row["min_credit"] > 0, "credits")
    require(row["duration_ns"] >= sink[-1], "duration")
    edges = [(t, 1) for t in sub] + [(t, -1) for t in recv]
    prev = depth = 0
    occupancy = [0, 0, 0]
    for now, delta in sorted(edges):
        occupancy[depth] += now - prev
        depth += delta
        require(0 <= depth <= 2, "client depth")
        prev = now
    require(depth == 0 and occupancy[2] > 0, "pipeline")
    occupancy[0] += row["duration_ns"] - prev
    nas, pc = row["nas_delta"], row["pc_delta"]
    for change in (nas, pc):
        if change is not None:
            require(len(change) == 2 and min(change) >= 0, "TCP counters")
    zero = nas == pc == [0, 0]
    require(not zero or "record" in row["hashes"], "no successful record")
    return dict(id=row["id"], zero_both=zero,
                recv_order=[i+1 for i in sorted(range(7), key=recv.__getitem__)],
                recv_gaps_ns=gaps(sorted(recv)), sink_gaps_ns=gaps(sink),
                outstanding_ns=occupancy,
                refill_before_partner=[sub[k+2] < recv[k+1] for k in (0, 2, 4)])


def summarize(rows, key):
    # Only the first six completions are full size. Keep the 1 MiB tail separate.
    require(all(x["recv_order"][-1] == 7 for x in rows), "short tail arrived early")
    g = [x[key] for x in rows]
    return dict(n=len(g), median_ms=[round(median(col)/1e6, 4) for col in zip(*g)],
                alternating=sum(min(t[:6:2]) > max(t[1:6:2]) for t in g),
                excluding_initial=sum(min(t[2:6:2]) > max(t[1:6:2]) for t in g),
                min_odd_ns=min(min(t[:6:2]) for t in g),
                max_even_ns=max(max(t[1:6:2]) for t in g),
                gap45_max=sum(t[4] == max(t) for t in g),
                gap45_max_after_first=sum(t[4] == max(t[1:]) for t in g),
                tail_longer_than_sixth=sum(t[6] > t[5] for t in g))


def reduce_trace(doc):
    require(doc["geometry_MiB"] == [8]*6 + [1] and doc["fit_allowed"] is False, "scope")
    rows = doc["rows"]
    require(len(rows) == len({x["id"] for x in rows}) ==
            len({x["hashes"]["csv"] for x in rows}) == 33, "inventory")
    reduced = [one(row) for row in rows]
    subsets = {"all": reduced, "zero_both": [d for d in reduced if d["zero_both"]],
               "nas_positive": [d for d, r in zip(reduced, rows) if r["nas_delta"][0] > 0]}
    require(sum(len(subsets[k]) for k in ("zero_both", "nas_positive")) == len(rows),
            "unclassified TCP observations")
    summary = {}
    for name, group in subsets.items():
        summary[name] = {k: summarize(group, k + "_gaps_ns") for k in ("recv", "sink")}
        summary[name]["first_two_reversed"] = sum(d["recv_order"][:2] == [2, 1] for d in group)
        summary[name]["all_three_refilled_early"] = sum(all(d["refill_before_partner"]) for d in group)
    return dict(summary=summary, rows=reduced, fit_allowed=False)


def replay(folder):
    manifest = json.loads((folder / "manifest.json").read_bytes())
    for name in ("input.json", "result.json"):
        raw = (folder / name).read_bytes()
        require(hashlib.sha256(raw).hexdigest() == manifest["attachments"][name], name)
    result = reduce_trace(json.loads((folder / "input.json").read_bytes()))
    require(result == json.loads((folder / "result.json").read_bytes()), "replay")
    return result["summary"]


if __name__ == "__main__":
    print(json.dumps(replay(Path(sys.argv[1])), indent=2, sort_keys=True))
