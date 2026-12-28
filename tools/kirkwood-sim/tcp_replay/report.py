# SPDX-License-Identifier: GPL-3.0-or-later
"""Align events only on their own clocks. No classification from elapsed time."""

from collections import Counter, defaultdict
from pathlib import Path
from statistics import median

from mem04.transfer import check
from mem04b import ack, paired, web

from .archive import B2, count, read

HERE = Path(__file__).resolve().parent
E = HERE.parents[2] / "wiki/docs/testing/evidence"
DATA = E / "tcp-replay/v1"
SOURCES = dict(
    b04="sim07/v1/sim07-arm926-b04.json",
    b05="sim07/v2/sim07b-arm926-b05.json",
    f6="eth06/f6-86-v1/smb.json",
    igb="eth06/physical-94-v1/igb.json",
    **{k: f"mem04b/v1/{k}.json" for k in ("web", "paired", "ack")},
)


def gaps(sinks):
    spans = [t - u for t, u in zip(sinks, [0] + sinks[:-1], strict=True)]
    check(min(spans) >= 0, "sink order")
    return spans


def delivery(row):
    rows = row["rows"]
    sinks = [r[2] for r in rows]
    spans = gaps(sinks)
    i = spans.index(max(spans))
    submit, recv, sink = rows[i]
    check(submit <= recv <= sink <= sinks[-1] <= row["duration_ns"], "delivery clock")
    groups = []
    for j, d in enumerate(spans, 1):
        if d >= 150000000:
            if not groups or groups[-1][-1] != j - 1:
                groups.append([])
            groups[-1].append(j)
    return {
        "submits_during_gap": [
            j + 1 for j, r in enumerate(rows) if sink - spans[i] < r[0] < sink
        ],
        "read": i + 1,
        "n": len(spans),
        "gap_ns": spans[i],
        "submit_ns": submit,
        "recv_ns": recv,
        "sink_ns": sink,
        "previous_ns": sink - spans[i],
        "remaining": len(rows) - 1 - i,
        "to_get_end_ns": row["duration_ns"] - sink,
        "tail_ns": row["duration_ns"] - sinks[-1],
        "groups_ge150ms": groups,
        "ge200ms": [j for j, d in enumerate(spans, 1) if d >= 200000000],
        "peaks": [max(group, key=lambda j: spans[j - 1]) for group in groups],
    }


def closure(row):
    m = web.measure(row)
    w = row["wire"]
    t = row["results"][0]
    return (
        m["rto"] == 0
        and m["probes"] == m["retrans"] == 1
        and t["final_retrans"] - t["end_retrans"] == 1
        and m["repeat_B"] == t["retrans_B"] == w["fin_body_B"] == 0
        and w["ack"] == w["last_end"] == w["fin_seq"]
        and w["last_ns"] <= w["ack_ns"] < w["fin_ns"]
    )


def http(data, archive):
    groups = defaultdict(list)
    for name, series in data.items():
        for r, trace in zip(series["rows"], archive["web"][name]["cases"], strict=True):
            check(r["wire"] == trace["wire"], "HTTP pairing")
            check(
                trace["wire"]["fin_ns"]
                <= trace["client_fin_ns"]
                <= trace["server_ack_ns"],
                "close order",
            )
            groups[r["case"].get("close", "immediate")].append(r)
    out = {}
    for name, rows in groups.items():
        matches = [r for r in rows if closure(r)]

        def summary(block):
            metrics = [web.measure(r) for r in block]
            return (
                dict(
                    n=len(block),
                    **{
                        k: median(m[k] for m in metrics)
                        for k in ("client_ms", "total_ms", "eof_ms", "fin_minus_ack_ms")
                    },
                )
                if block
                else {"n": 0}
            )

        out[name] = {
            "all": summary(rows),
            "D": summary(matches),
            "retrans": sum(t["results"][0]["final_retrans"] for t in rows),
            "zero_payload": sum(
                t["results"][0]["final_retrans"] > 0
                and t["results"][0]["retrans_B"] == 0
                for t in rows
            ),
        }
    return out


def summarize(rows):
    c = Counter()
    for r in rows:
        c.update(r)
    return dict(c)


def history(a, igb):
    pairs = a["pairs"]
    sides = [
        count(t["total_retrans"], t["bytes_retrans"])
        for p in pairs
        for w in p["windows"]
        for t in w.values()
    ]
    proxies = [p["proxy"] for p in pairs if "proxy" in p]
    [b] = [p for p in pairs if p["sha256"] == B2]
    v = b["proxy"]
    durations = [y - x for x, y in v["data_ns"]]
    i = durations.index(max(durations))
    first, last = v["sample_ns"]
    check(first < 0 and last > v["get_ns"] and min(durations) > 0, "GET coverage")
    capture = a["igb"]
    check(capture["capture"] == igb["capture_sha256"], "igb pin")
    pc, nas, fin1, fin2, final = capture["events"]
    check(
        [e["side"] for e in capture["events"]] == ["pc", "nas", "pc", "nas", "pc"]
        and all(e["size"] == 0 and e["flags"] == 17 for e in (fin1, fin2))
        and all(
            e["seq"] + e["size"] == fin["seq"] for e, fin in ((pc, fin1), (nas, fin2))
        )
        and final["flags"] == 16
        and final["size"] == 0
        and fin1["ack"] == fin2["seq"]
        and fin2["ack"] == fin1["seq"] + 1
        and final["ack"] == fin2["seq"] + 1,
        "FIN accounting",
    )
    return {
        "guest": {k: summarize(v.values()) for k, v in a["guest"].items()},
        "tx": summarize(count(*r[1:]) for r in a["tx"]),
        "pairs": len(pairs),
        "incomplete": sum(not p["windows"] for p in pairs),
        "directions": summarize(sides),
        "proxies": len(proxies),
        "later_frame": sum(p["frames_after_sample"] > 0 for p in proxies),
        "igb": capture["events"],
        "reader_first": {
            k: sum(len(t["cases"]) for t in a["tap"].values() if t["smb"] == s)
            for k, s in [("smb", True), ("tcp", False)]
        },
        "b2": dict(
            read=i + 1,
            transit_ns=durations[i],
            remaining=len(durations) - i - 1,
            sink_gap_ns=gaps(v["sinks_ns"])[i],
            sample_span_ns=last - first,
            after_sample_B=v["server_B"] - v["server_acked_B"],
            window=b["windows"][0],
            **{
                k: v[k]
                for k in (
                    "get_ns",
                    "last_sink_to_end_ns",
                    "end_to_proxy_eof_ns",
                    "end_to_sample_ns",
                    "first_frame_to_eof_ns",
                    "last_frames_B",
                )
            },
        ),
    }


def report(archive):
    def source(name):
        return read(E / SOURCES[name])

    apps = {
        f"{name}-{j}": delivery(r)
        for name in ("b04", "b05")
        for j, r in enumerate(source(name)["windows"])
        if r["read_MiB"] == 1
    }
    apps.update(
        {
            r["id"]: delivery(r)
            for r in source("f6")["results"]
            if r["max_read_B"] == 1048576
        }
    )
    edge = paired.predictions(source("paired")["edge"], True)
    audit = ack.report(source("ack"))
    cases = {r["timing"]: r for r in audit["cases"] if r["arm"] == "544"}
    native = cases["native"]
    model = {
        "edge": {k: edge[k] for k in ("all", "long")},
        "extra_B": native["first_B"] - cases["delay"]["first_B"],
        "ack_B": native["ack_advance_B"][0],
        "goals_B": native["goals_B"],
        "conditional": audit["conditional_unique_exact"],
        "n": len(audit["cases"]),
    }
    return {
        "model": model,
        "delivery": apps,
        "http": http(source("web"), archive),
        "history": history(archive, source("igb")),
    }
