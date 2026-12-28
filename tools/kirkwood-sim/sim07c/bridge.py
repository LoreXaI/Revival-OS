# SPDX-License-Identifier: GPL-3.0-or-later
"""Relative byte spans of write four only. No absolute clocks, payloads or addresses."""

import itertools
import json
import sys
from hashlib import sha256
from pathlib import Path

from qk01.eth06.sequence import _insert

LO = 3 * 65536
HI = 4 * 65536
SLOT = 1538 * 80
FIELDS = ["in_ns", "wire_ns", "service_ns", "out_ns", "edge", "B", "ts", "sack"]


def check(ok, label):
    if not ok:
        raise ValueError(label)


def extract(path):
    payload = path.read_bytes()
    cases = []
    for line in payload.splitlines():
        obj = json.loads(line)
        case = obj["case"]
        tx, rx = obj["results"][:: 1 - 2 * case["source"]]
        link = obj["link"]
        trace = obj["trace"]
        rows = link["rows"]
        check(
            trace["unique_B"] == 12 * 65536
            and tx["mss_start"] == tx["mss_end"] == 1448,
            "coverage",
        )
        check(sum(not r["out_ns"] for r in rows) == link["dropped_frames"], "drops")
        selected = [
            r for r in rows if LO <= r["edge"] < HI or (not r["B"] and r["edge"] == HI)
        ]
        check(sum(r["B"] for r in selected) == 65536 + tx["retrans_B"], "outside block")
        cases.append(
            {
                "case": case,
                "drops": link["dropped_frames"],
                "cross_drop": link["cross_drop"],
                "cross_served": link["cross_served"],
                "late_ns": link["max_release_late_ns"],
                "retr": tx["retrans"],
                "repeated_B": tx["retrans_B"],
                "dsack": tx["dsack_dups"],
                "dsack_packets": trace["dsack_packets"],
                "probes": tx["global_loss_probes"],
                "ooo": rx["ooo"],
                "errors": [
                    [r[k] for k in ("rx_dropped", "rx_errors", "rx_missed", "rx_fifo")]
                    for r in (tx, rx)
                ],
                "rows": [[r.get(k) for k in FIELDS] for r in selected],
            }
        )
    return {"origin": sha256(payload).hexdigest(), "fields": FIELDS, "cases": cases}


def queue_replay(data, depth, shift):
    # Independent backlog recursion. Each arriving packet sees outstanding work
    # after service since the preceding arrival. Equal dates give x precedence.
    hit = next(r for r in data if r["edge"] <= LO + 4 * 1448 < r["edge"] + r["B"])
    events = [(r["wire_ns"], 1, i, (r["B"] + 90) * 80) for i, r in enumerate(data)]
    events.extend((hit["wire_ns"] + shift + j * SLOT, 0, j, SLOT) for j in range(16))
    pending = last = 0
    losses = [[], []]
    for now, lane, i, work in sorted(events):
        pending = max(0, pending - (now - last))
        last = now
        if pending + work > depth * SLOT:
            losses[lane].append(i)
        else:
            pending += work
    return losses


def episode(c):
    info = {k: v for k, v in c.items() if k != "rows"}
    case = c["case"]
    rows = [dict(zip(FIELDS, r, strict=True)) for r in c["rows"]]
    data = [r for r in rows if r["B"]]
    acks = [r for r in rows if not r["B"]]
    check(all(a["in_ns"] <= b["in_ns"] for a, b in itertools.pairwise(rows)), "clock")
    emitted = []
    for r in data:
        r["repeat"] = _insert(emitted, r["edge"], r["edge"] + r["B"])
        check(r["repeat"] in (0, r["B"]), "partial")
    check(
        emitted == [(LO, HI)]
        and sum(r["repeat"] for r in data) == c["repeated_B"]
        and sum(bool(r["repeat"]) for r in data) == c["retr"],
        "data",
    )
    check(sum(r["out_ns"] is None for r in data) == c["drops"], "drop count")
    if case["scenario"] == "shared":
        depth = case.get("depth", 8)
        x, d = queue_replay(data, depth, case.get("shift_ns", 0))
        check(
            d == [i for i, r in enumerate(data) if r["out_ns"] is None]
            and len(x) == c["cross_drop"]
            and c["cross_served"] + len(x) == 16,
            "FIFO",
        )
        expected = max(0, 17 - depth) if case.get("shift_ns", 0) <= 0 else 0
        info.update(
            predicted_drops=expected,
            cross_loss_index=x,
            drops_by_offset=[len(queue_replay(data, depth, s)[1]) for s in (-1, 0, 1)],
        )
    recv = sorted(
        (r for r in data if r["out_ns"] is not None), key=lambda r: r["out_ns"]
    )
    delivered = []
    first = fill = None
    for j, r in enumerate(recv):
        edge = delivered[0][1] if delivered and delivered[0][0] == LO else LO
        if first is None and r["edge"] > edge:
            first = j
            hole = edge
        if first is not None and fill is None and r["edge"] == hole:
            fill = j
        _insert(delivered, r["edge"], r["edge"] + r["B"])
    check(delivered == [(LO, HI)], "reassembly")
    final = next(r for r in acks if r["edge"] == HI)
    info.update(
        ack_in_ns=final["in_ns"],
        ack_out_ns=final["out_ns"],
        first_copy_ns=next((r["in_ns"] for r in data if r["repeat"]), None),
        first_sack_ns=next((r["in_ns"] for r in acks if r["sack"]), None),
    )
    if first is not None:
        check(fill is not None, "unfilled")
        jump = recv[first]
        new = recv[fill]
        old = next(r for r in data if r["edge"] == hole)
        stamps = [r["ts"] for r in recv[first : fill + 1]]
        covered = None not in stamps
        info["gap"] = {
            "bounds": [hole, jump["edge"]],
            "before": fill - first,
            "jump_ns": jump["out_ns"],
            "fill_ns": new["out_ns"],
            "original_ns": old["out_ns"],
            "copy": bool(new["repeat"]),
            "dt_jump": new["ts"] - jump["ts"] if covered else None,
            "dt_max": new["ts"] - max(stamps[:-1]) if covered else None,
        }
    return info


def report(series):
    check(series["fields"] == FIELDS, "schema")
    cases = [episode(c) for c in series["cases"]]
    gaps = [x["gap"] for x in cases if "gap" in x]
    scores = {}
    for anchor in ("dt_jump", "dt_max"):
        pairs = [(g[anchor], g["copy"]) for g in gaps if g[anchor] is not None]
        scores[anchor] = {
            "total": len(gaps),
            "covered": len(pairs),
            "ties": sum(d == 0 for d, _ in pairs),
            "tp": sum(d > 0 and y for d, y in pairs),
            "fn": sum(d <= 0 and y for d, y in pairs),
            "fp": sum(d > 0 and not y for d, y in pairs),
            "tn": sum(d <= 0 and not y for d, y in pairs),
        }
    return {"scores": scores, "cases": cases}


if __name__ == "__main__":
    print(
        json.dumps(
            {
                tag: extract(Path(p))
                for tag, p in zip(("G", "G3"), sys.argv[1:], strict=True)
            },
            separators=(",", ":"),
        )
    )
