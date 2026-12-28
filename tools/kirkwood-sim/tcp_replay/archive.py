# SPDX-License-Identifier: GPL-3.0-or-later
"""Private reduction. Export deltas only. Never load code from an archive."""

import csv
import itertools
import json
from collections import Counter

from mem04.transfer import check, digest


def read(path):
    return json.loads(path.read_bytes())


def count(n, size, probes=None):
    check(n >= 0 and size >= 0, "counter reset")
    out = Counter(
        rows=1,
        positive=int(n > 0),
        retrans=n,
        retrans_B=size,
        zero_payload=int(n > 0 and size == 0),
    )
    if probes is not None:
        out.update(
            probes=probes,
            with_probes=int(probes > 0),
            probe_without_local_retrans=int(probes > 0 and n == 0),
        )
    return out


def guests(path):
    rows = Counter()
    for line in path.read_text().splitlines():
        d = json.loads(line)
        t = d["results"][d["case"]["source"]]
        z = d["trace"]
        hist = (
            Counter(r[3] for r in z["segments"] if r[3])
            if "segments" in z
            else {int(k): v for k, v in z["repeated_hist"].items()}
        )
        check(
            (sum(hist.values()), sum(k * v for k, v in hist.items()))
            == (t["retrans"], t["retrans_B"]),
            "overlap",
        )
        rows.update(count(t["retrans"], t["retrans_B"], t["global_loss_probes"]))
    return dict(rows)


def proxy(folder, rows, detail):
    wire = folder / "wire.json"
    get = folder / "get.csv"
    with get.open() as stream:
        events = list(csv.DictReader(stream))

    def marks(event):
        return [int(r["end_ns"]) for r in events if r["event"] == event]

    begin, end = marks("begin")[0], marks("end")[-1]
    lane = read(wire)["lanes"]["server_to_client"]
    sample = rows[-1]["pc"]["tcp"]["sample_ns"]
    frames = lane["frames"]
    out = {
        "wire": digest(wire),
        "get": digest(get),
        "get_ns": end - begin,
        "last_sink_to_end_ns": end - marks("sink")[-1],
        "end_to_sample_ns": sample - end,
        "end_to_proxy_eof_ns": lane["eof_ns"] - end,
        "first_frame_to_eof_ns": lane["eof_ns"] - frames[0][3],
        "frames_after_sample": sum(f[3] > sample for f in frames),
    }
    if detail:
        data = [f for f in frames if f[1] == "transform" and f[2] == 1048656]
        check(len(data) == len(marks("sink")) == 49, "B2 dose")
        out.update(
            server_B=lane["total_B"],
            server_acked_B=rows[-1]["nas"]["tcp"]["bytes_acked"],
            last_frames_B=[f[2] + 56 for f in frames[frames.index(data[-1]) + 1 :]],
            data_ns=[[f[3] - begin, f[4] - begin] for f in data],
            sinks_ns=[x - begin for x in marks("sink")],
            sample_ns=[r["pc"]["tcp"]["sample_ns"] - begin for r in rows],
        )
    return out


B2 = "48c62d3c948e3516e7e26470ac208ab76fe590f6d60b4fec01df9cf4733db5e6"


def pair(path):
    rows = read(path)["rows"]
    out = {"sha256": digest(path), "windows": []}
    for a, b in itertools.pairwise(rows):
        window = {}
        for side in ("nas", "pc"):
            x, y = a[side]["tcp"], b[side]["tcp"]
            check(
                all(x[k] == y[k] and x[k] is not None for k in ("cookie", "inode")),
                "socket",
            )
            keys = "total_retrans bytes_retrans bytes_sent bytes_received dsack_dups rcv_ooopack total_rto data_segs_in data_segs_out"
            window[side] = {
                k: y[k] - x[k]
                for k in keys.split()
                if x.get(k) is not None and y.get(k) is not None
            }
        out["windows"].append(window)
    if path.with_name("wire.json").exists():
        out["proxy"] = proxy(path.parent, rows, out["sha256"] == B2)
    return out


def close(folder):
    from qk01.eth06.peer92.decode import decode
    from qk01.eth06.sequence import _distance

    capture = folder / "capture.bin"
    obs = folder / "on-observer.json"
    pairfile = folder.with_name(folder.name + "-on") / "endpoint-pair.json"
    stamp = read(pairfile)["rows"][-1]["pc"]["tcp"]["reply_ns"]
    meta = read(obs)["capture"]
    packets, timers = decode(capture.read_bytes(), meta, meta["stopped"]["client_port"])
    base = {
        k: next(p["seq"] + 1 for p in packets if p["kind"] == k and p["flags"] & 2)
        for k in (1, 2)
    }
    last = {
        k: max(i for i, p in enumerate(packets) if p["kind"] == k and p["length"])
        for k in base
    }
    selected = []
    for i, p in enumerate(packets):
        if i in last.values() or p["flags"] & 5 or i == len(packets) - 1:
            k = p["kind"]
            selected.append(
                {
                    "side": "nas" if k == 1 else "pc",
                    "ns": p["ns"] - stamp,
                    "seq": _distance(p["seq"], base[k]),
                    "ack": _distance(p["ack"], base[3 - k]),
                    "flags": p["flags"],
                    "size": p["length"],
                }
            )
    return {
        "capture": digest(capture),
        "observer": digest(obs),
        "pair": digest(pairfile),
        "packets": len(packets),
        "timers": len(timers),
        "events": selected,
    }


def extract(root):
    eth = root / "eth-06"
    paths = [
        p
        for d in ("eth-06/b", "sys-01", "mem03-close")
        for p in (root / d).rglob("endpoint-pair.json")
    ]
    pairs = sorted(map(pair, paths), key=lambda p: p["sha256"])
    tx = []
    for p in (eth / "b").rglob("pair.json"):
        if "mock" in str(p.relative_to(root)):
            continue
        d = read(p)
        if d.get("status") == "complete" and "tcp" in d["result"].get("tx", {}):
            t = d["result"]["tx"]
            tx.append(
                [
                    digest(p),
                    t["tcp"]["total_retrans"],
                    t["tcp"]["bytes_retrans"],
                    t["global_delta"]["TCPLossProbes"],
                ]
            )
    qk = {k: (eth / "a" / k).glob("*.jsonl") for k in ("qk", "qk2")}
    qk.update(
        {d: (root / d).rglob("guest.jsonl") for d in ("sim-07c", "mem-04", "mem-04b")}
    )
    guest = {
        k: {
            digest(p): guests(p)
            for p in sorted(paths)
            if p.parent.name not in ("web", "web-fin", "pilot")
        }
        for k, paths in qk.items()
    }
    return {
        "pairs": pairs,
        "tx": sorted(tx),
        "guest": guest,
        "web": {
            s: web_tail(root / "mem-04b" / s / "guest.jsonl")
            for s in ("web", "web-fin")
        },
        "tap": tap_tails(eth),
        "igb": close(eth / "b/f6-p4-peer-diagnostic/eth06-f6-92-p4-igb-01"),
    }


def web_tail(path):
    from mem04b.web import compact

    cases = []
    with path.open() as stream:
        for line in stream:
            row = json.loads(line)
            a, b = [f["events"] for f in row["trace"]["connections"][0]["directions"]]
            [server] = [e for e in a if e["flags"] & 1]
            [client] = [e for e in b if e["flags"] & 1]
            compact(row)
            w = row["wire"]
            check(
                server["ns"] <= client["ns"]
                and b[-1]["ack"] == w["last_end"] + 1
                and a[-1]["ack"] == w["get_B"] + 1,
                "FIN exchange",
            )
            cases.append(
                {"wire": w, "client_fin_ns": client["ns"], "server_ack_ns": a[-1]["ns"]}
            )
    return {"sha256": digest(path), "cases": cases}


def tap_tails(eth):
    from qk01.eth06.peer92.reduce93 import tap

    paths = list((eth / "b/f6-peer92-pc/guest-output-02").glob("tap-100*.json"))
    paths += list((eth / "b/f6-peer93-pc-r2").glob("*-output-02/tap.pcap"))
    tails = {}
    for path in sorted(paths):
        smb = path.suffix == ".pcap"
        flows = tap(path).values() if smb else [read(path)["tap"]]
        cases = []
        for flow in flows:
            check(not any(p["flags"] & 4 for p in flow), "reset")
            first, second = [p for p in flow if p["flags"] & 1]
            sender = 1 if smb else 2
            last = next(
                p for p in reversed(flow) if p["kind"] == sender and p["length"]
            )
            check(
                first["kind"] == 3 - sender
                and second["kind"] == sender
                and first["length"] == second["length"] == 0
                and last["ns"] <= first["ns"]
                and second["ack"] == (first["seq"] + 1) % 2**32
                and flow[-1]["ack"] == (second["seq"] + 1) % 2**32,
                "reader first",
            )
            cases.append(
                {
                    "last_B": last["length"],
                    "reader_fin_ns": first["ns"] - last["ns"],
                    "writer_fin_ns": second["ns"] - last["ns"],
                }
            )
        tails[digest(path)] = {"smb": smb, "cases": cases}
    return tails
