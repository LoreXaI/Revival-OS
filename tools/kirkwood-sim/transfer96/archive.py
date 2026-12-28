# SPDX-License-Identifier: GPL-3.0-or-later
"""Rebuild only missing features from verified archives, without private identities."""

import csv
from bisect import bisect_left, bisect_right
from itertools import pairwise

from phy01 import clock, igb, smb, windows
from phy01.transfer import read
from sim07c import gro

from . import canonical, check, source


def historical(root):
    native = source("native")
    block = "eth06-f1-matched4-ge0-01"
    records = {}
    for folder, pin, ids in (
        (
            root / "f1-nas" / block,
            native["manifests"][block],
            ["eth06-f1-matched4-03", "eth06-f1-matched4-05"],
        ),
        (
            root / "return-83/single-83k",
            source("single")["archive"]["sha256"],
            ["eth06-83k-ge0-tx", "eth06-83k-ge1-tx"],
        ),
    ):
        files = read(folder / "manifest.json", pin)
        for name in ids:
            leaf = name + "/pair.json"
            d = read(folder / leaf, files[leaf])
            r = d["result"]
            t, u = r["tx"]["tcp"], r["rx"]["tcp"]
            check(
                d["status"] == "complete"
                and r["integrity"]
                and not r["fit_allowed"]
                and r["id"] == name
                and r["MiB"] == 32
                and r["rate_MiB_s"] == 4
                and r["rate_match"]
                and t["total_retrans"] == t["bytes_received"] == 0
                and t["bytes_acked"] == 32 << 20
                and t["segs_in"] == u["segs_out"]
                and d["details"]["tx"]["before"]["tcp"]["snd_mss"] == 1448,
                "reference",
            )
            records[name] = {
                "pair_sha256": files[leaf],
                "manifest": pin,
                "peer": r["target"],
                "source": r["source"],
                "reverse": t["segs_in"],
            }
    return records


def trace(session, packets, wire, row):
    with (session / "get.csv").open() as stream:
        start = int(next(csv.DictReader(stream))["start_ns"])
    series, _ = clock.observations(
        packets, wire["lanes"]["server_to_client"], start, row
    )
    reads = []
    for ts, spans, acks in series:
        dates = [t for t, _ in acks]
        lo = spans[0][0]
        check(all(x[1] == y[0] for x, y in pairwise(spans)), "96 contiguous")
        reads.append(
            {
                "dt": [v - u for u, v in pairwise(ts)],
                "changes": [
                    [i, x - lo, y - x]
                    for i, (x, y) in enumerate(spans)
                    if y - x != gro.MSS
                ],
                "acks": [
                    [t - ts[0], a - lo]
                    for t, a in acks[
                        bisect_left(dates, ts[0]) - 1 : bisect_right(dates, ts[-1])
                    ]
                ],
            }
        )
    return reads


def vectors(packets, left, right):
    seen = set()
    sizes = []
    repeats = []
    for p in packets:
        if p["kind"] == 2 and p["length"] and left <= p["ns"] <= right:
            key = (p["seq"], p["length"])
            (repeats if key in seen else sizes).append(p["length"])
            seen.add(key)
    return {"sizes": sizes, "repeats": repeats}


def client(folder, pin, observer=None):
    files = read(folder / "manifest.json", pin)

    def member(name):
        return read(folder / name, files[name])

    pair = member("endpoint-pair.json")["rows"]
    wire = member("wire.json")
    x, y = [r["pc"]["tcp"] for r in pair]
    check(x["cookie"] == y["cookie"] and x["inode"] == y["inode"], "client socket")
    a, b = x["sample_ns"], y["sample_ns"]
    frames = wire["lanes"]["client_to_server"]["frames"]
    check(
        all(not (u < a < v or u < b < v) for _, _, _, u, v in frames), "frame crossing"
    )
    bodies = [
        n for _, kind, n, u, v in frames if kind == "transform" and a <= u <= v <= b
    ]
    with (folder / "get.csv").open() as stream:
        timeline = list(csv.DictReader(stream))
    start, end = int(timeline[0]["start_ns"]), int(timeline[-1]["end_ns"])
    inside = [
        (n, u, v)
        for _, kind, n, u, v in frames
        if kind == "transform" and a <= u <= v <= b
    ]
    check(
        timeline[0]["event"] == "begin"
        and timeline[-1]["event"] == "end"
        and a < start < end < b,
        "GET brackets",
    )
    phases = {
        "before": [n for n, u, v in inside if v < start],
        "during": [n for n, u, v in inside if start <= u <= v <= end],
        "after": [n for n, u, v in inside if u > end],
    }
    check(phases["before"] + phases["during"] + phases["after"] == bodies, "GET edges")
    fields = (
        "bytes_acked",
        "bytes_sent",
        "bytes_retrans",
        "data_segs_out",
        "total_retrans",
        "dsack_dups",
        "total_rto",
    )
    result = {
        "manifest": pin,
        "wire": files["wire.json"],
        "pair": files["endpoint-pair.json"],
        "tcp": {k: y[k] - x[k] for k in fields},
        "bodies": bodies,
        "phases": phases,
    }
    if observer:
        block, obs = observer
        meta, port = clock.metadata(obs, wire, pair)
        raw = (block / "capture.bin").read_bytes()
        packets, timers = clock.decode(raw, meta, port)
        check(not timers, "timers")
        result["visible"] = vectors(packets, a, b)
        if block.name == "phy01-igb96-01":
            row = clock.admitted(folder, pin, clock.MIB, clock.MIB)
            result["reads"] = trace(folder, packets, wire, row)
    return result


def extract(root):
    root = root.resolve()
    physical = root / "phy-01/physical"
    eth = root / "eth-06/b"
    for k in ("off01", "off02"):
        d = source(k)
        check(
            canonical(windows.extract(physical / d["id"], d["manifest_sha256"])) == d,
            "RAM",
        )
    s = source("smb")
    block = physical / "phy01-smb96-abba-01-r3"
    check(canonical(smb.replay(block, s["source_sha256"])) == s, "SMB")
    cases = {
        r["slot"]: client(block / r["id"], r["manifest_sha256"]) for r in s["rows"]
    }
    block = physical / "phy01-igb96-01"
    d = source("igb")
    check(canonical(igb.reduce(block, d["source_sha256"])) == d, "igb")
    for row in d["rows"]:
        mode = row["arm"]
        sensor = None
        if mode == "on":
            c = source("clock")
            sensor = block, read(block / "on-status.json", c["observer_sha256"])
        cases[mode] = client(
            block / (block.name + "-" + mode), row["manifest_sha256"], sensor
        )
    old = source("old")
    block = eth / "f6-p4-peer-diagnostic/eth06-f6-92-p4-igb-01"
    index = read(block / "manifest.json", old["block_sha256"])
    obs = read(block / "on-observer.json", index["on-observer.json"])
    check(
        index["capture.bin"]
        == old["capture_sha256"]
        == obs["capture"]["stopped"]["sha256"],
        "94 pin",
    )
    info = read(block / "result.json", index["result.json"])["cases"][1]
    cases["94"] = client(
        block.parent / info["id"], info["manifest_sha256"], (block, obs)
    )
    return {
        "schema": "transfer96-history-1",
        "fit_allowed": False,
        "controls": controls(root),
        "reference": historical(eth),
        "client": cases,
    }


def controls(root):
    """Match only the sealed proxy subset, including diagnostic and excluded runs."""
    from hashlib import sha256

    index = {
        p["sha256"]: p["proxy"]["wire"]
        for p in source("archive")["pairs"]
        if "proxy" in p
    }
    output = {}
    for folder in ("eth-06/b", "sys-01", "mem03-close"):
        for path in (root / folder).rglob("endpoint-pair.json"):
            pin = sha256(path.read_bytes()).hexdigest()
            if pin not in index:
                continue
            pair = read(path, pin)["rows"]
            x, y = [r["pc"]["tcp"] for r in (pair[0], pair[-1])]
            wire = read(path.with_name("wire.json"), index[pin])
            frames = wire["lanes"]["client_to_server"]["frames"]
            payload = [
                n
                for _, kind, n, u, v in frames
                if kind == "transform" and x["sample_ns"] <= u <= v <= y["sample_ns"]
            ]
            output[pin] = {
                "bodies": payload,
                "tcp": {
                    k: y[k] - x[k]
                    for k in (
                        "bytes_acked",
                        "bytes_sent",
                        "bytes_retrans",
                        "data_segs_out",
                        "total_retrans",
                    )
                },
            }
    check(output.keys() == index.keys(), "historical coverage")
    return output
