# SPDX-License-Identifier: GPL-3.0-or-later
"""Retrospective only. The optional extractor reads closed local ETH-06 archives."""

import gzip
import itertools
import json
import sys
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path

from qk01.eth06.sustained import require
from sim07.tcp import ROOT, data, signatures
from sim07b.episodes import _sources, serialize

PUBLIC = ROOT.parent / "ritrasmissioni/v1"


def digest(payload):
    return sha256(payload).hexdigest()


def pair_balance(lab):
    from eth06.peer92.history import SOURCES

    rows = {
        r["pins"]["endpoint-pair.json"]: r
        for r in _sources()[0]
        if r["pc_ooo"] is not None
    }
    index = json.loads((lab / "eth-06/a/f6-92/peer/index.json").read_bytes())
    result = {}
    for j in SOURCES:
        if j == 0:
            continue
        for path in index[j]:
            raw = (lab / path / "endpoint-pair.json").read_bytes()
            key = digest(raw)
            row = rows.pop(key)
            samples = json.loads(raw)["rows"]

            def delta(side, field, samples=samples):
                return samples[-1][side]["tcp"][field] - samples[0][side]["tcp"][field]

            require(
                delta("nas", "total_retrans") == row["delta"]["total_retrans"], "socket"
            )
            result[key] = [delta("pc", "data_segs_in"), delta("pc", "bytes_received")]
    require(not rows and len(result) == 77, "history coverage")
    return result


def stamp94(base):
    from eth06.peer92.decode import decode
    from eth06.sequence import _distance

    block = base / "f6-p4-peer-diagnostic/eth06-f6-92-p4-igb-01"
    igb = data("physical-94-v1/igb")
    raw = (block / "capture.bin").read_bytes()
    require(digest(raw) == igb["capture_sha256"], "capture")
    meta = json.loads((block / "on-observer.json").read_bytes())["capture"]
    packets, timers = decode(raw, meta, meta["stopped"]["client_port"])
    rx = [p for p in packets if p["kind"] == 1]
    require(not timers and rx[0]["flags"] & 2, "SYN")
    events = []
    for p in rx:
        if not p["length"]:
            continue
        opt = bytes.fromhex(p["opts"])
        require(len(opt) == 12 and opt[:4] == bytes([1, 1, 8, 10]), "timestamp option")
        start = _distance(p["seq"], rx[0]["seq"] + 1)
        events.append((start, p["length"], int.from_bytes(opt[4:8], "big"), p["ns"]))
    obs = igb["observer"]
    require(len(events) == obs["data_events"] and not obs["overlap_B"], "coverage")
    first = next(i for i, e in enumerate(events) if e[0] == obs["holes"][0]["end"])
    final = max(
        i for i, e in enumerate(events) if e[0] < obs["delivery"][46]["range_B"][1]
    )
    seq, _, ts, time = events[first]
    # Only relative offsets. No absolute TSval, endpoints, payload or clock.
    frames = []
    ordered = sorted(events)
    from bisect import bisect_left

    for r in obs["delivery"]:
        lo, hi = r["range_B"]
        parts = ordered[bisect_left(ordered, (lo,)) : bisect_left(ordered, (hi,))]
        require(
            hi - lo == 1048712
            and parts
            and parts[0][0] == lo
            and parts[-1][0] + parts[-1][1] == hi
            and sum(n for s, n, t, u in parts) == hi - lo,
            "frame boundary",
        )
        frames.append([[s - lo, n] for s, n, t, u in parts if n != 1448])
    return {
        "short_by_read": frames,
        "capture": igb["capture_sha256"],
        "events": len(events),
        "backwards": sum(
            _distance(b[2], a[2]) < 0 for a, b in itertools.pairwise(events)
        ),
        "fields": ["offset_B", "length_B", "stamp_delta", "elapsed_ns"],
        "tail": [
            [s - seq, n, _distance(t, ts), u - time]
            for s, n, t, u in events[first : final + 1]
        ],
    }


def windows(base):
    admitted = {
        p["pair_sha256"]: w["index"]
        for w in data("f6-86-v1/ack-counters")["windows"]
        if w["status"] == "complete"
        for p in w["flows"]
    }
    char = json.loads((ROOT / "char-94-v1/flows.json").read_bytes())
    r4 = {p["pair_sha256"]: w["position"] for w in char for p in w["flows"]}
    native = {
        w["id"]
        for w in json.loads((ROOT / "retrospective-v1/native.json").read_bytes())[
            "rows"
        ]
    }
    groups = defaultdict(list)
    for label, folder in [
        ("native", "f1-nas"),
        ("single", "network-single2"),
        ("multi", "network-multi/eth06-f1-multi-01"),
        ("repeat", "network-repeats"),
        ("83", "return-83"),
        ("85", "vendor85"),
        ("94", "f6-94-characterize"),
    ]:
        for path in sorted((base / folder).rglob("pair.json")):
            raw = path.read_bytes()
            pin = digest(raw)
            if (label == "85" and pin not in admitted) or (
                label == "94" and pin not in r4
            ):
                continue
            obj = json.loads(raw)
            spec = obj["spec"]
            if (
                obj["status"] != "complete"
                or spec["source"] != "ge0"
                or spec["target"] not in ("ryzen", "pc")
            ):
                continue
            name = spec["id"]
            if label == "native" and name not in native:
                continue
            group = (
                name.rsplit("-", 1)[0] if label in ("multi", "repeat", "85") else name
            )
            if label == "83" and name.startswith("eth06-84"):
                group = "84/" + group
            else:
                group = label + "/" + group
            d = obj["details"]
            require(
                all(
                    side["verified"]
                    and side["before"]["tcp"]["cookie"]
                    == side["after"]["tcp"]["cookie"]
                    for side in d.values()
                ),
                "socket identity",
            )

            def dx(side, family, k, d=d):
                return d[side]["after"][family][k] - d[side]["before"][family][k]

            require(dx("rx", "tcp", "bytes_received") == spec["MiB"] << 20, "delivery")
            groups[group].append(
                {
                    "pin": pin,
                    "MiB": spec["MiB"],
                    "rate": spec["rate_MiB_s"],
                    "nic_deltas": {
                        k: dx(side, "nic", k)
                        for side, keys in (
                            (
                                "rx",
                                (
                                    "rx_crc_errors",
                                    "rx_dropped",
                                    "rx_errors",
                                    "rx_fifo_errors",
                                    "rx_missed_errors",
                                    "rx_over_errors",
                                ),
                            ),
                            (
                                "tx",
                                (
                                    "collisions",
                                    "tx_errors",
                                    "tx_dropped",
                                    "tx_fifo_errors",
                                ),
                            ),
                        )
                        for k in keys
                    },
                    "host_deltas": {
                        side: {
                            k: dx(side, "global", k)
                            for k in (
                                "InCsumErrors",
                                "TCPBacklogDrop",
                                "TCPSpuriousRTOs",
                                "TCPSpuriousRtxHostQueues",
                                "dropped",
                            )
                        }
                        for side in ("rx", "tx")
                    },
                    "nas_packets": dx("tx", "nic", "tx_packets"),
                    "nas_B": dx("tx", "nic", "tx_bytes"),
                    "nic_packets": dx("rx", "nic", "rx_packets"),
                    "nic_B": dx("rx", "nic", "rx_bytes"),
                    "pc_segments": dx("rx", "tcp", "segs_in"),
                    "pc_data": dx("rx", "tcp", "data_segs_in"),
                    "nas_data": dx("tx", "tcp", "data_segs_out"),
                    "retx": dx("tx", "tcp", "total_retrans"),
                    "gap_ns": max(d["rx"]["gap_ns"])
                    if isinstance(d["rx"]["gap_ns"], list)
                    else d["rx"]["gap_ns"],
                }
            )
    # Remove ACKs of the reverse socket on the same PC interface in the duplex case.
    other = (
        base
        / "network-multi/eth06-f1-multi-01/eth06-f1-multi-bi/eth06-f1-multi-bi-02/pair.json"
    )
    back = json.loads(other.read_bytes())["details"]["tx"]
    return {
        "groups": groups,
        "reverse_pin": digest(other.read_bytes()),
        "reverse_in": back["after"]["tcp"]["segs_in"]
        - back["before"]["tcp"]["segs_in"],
    }


def cluster(trace):
    obs = data("physical-94-v1/igb")["observer"]
    rows = trace["tail"]
    origin = obs["holes"][0]["end"]
    require(
        rows[0][0] == rows[0][2] == rows[0][3] == 0
        and trace["capture"] == data("physical-94-v1/igb")["capture_sha256"],
        "anchor",
    )
    cursor = obs["holes"][0]["start"]
    for s, n, t, u in sorted(rows):
        require(origin + s == cursor and n > 0, "coverage")
        cursor += n
    require(cursor == obs["delivery"][46]["range_B"][1], "READ end")
    require(all(b[3] >= a[3] for a, b in itertools.pairwise(rows)), "time order")
    result = []
    first_fill = obs["holes"][0]["first_fill_ns"]
    for h in obs["holes"]:
        fills = [(t, u) for s, n, t, u in rows if h["start"] <= s + origin < h["end"]]
        later = [
            (t, u) for s, n, t, u in rows if s + origin >= h["end"] and u < fills[0][1]
        ]
        require(
            len(fills) == h["fill_events"]
            and fills[-1][1] - later[0][1] == h["complete_ns"],
            "hole",
        )
        result.append(
            {
                "fills": len(fills),
                "newer_than_jump": min(t for t, u in fills) - later[0][0],
                "newer_than_all": min(t for t, u in fills) - max(t for t, u in later),
            }
        )
    end = obs["delivery"][46]["range_B"][1]
    tail_time = next(u for s, n, t, u in rows if origin + s + n == end)
    return {
        "holes": result,
        "remaining_ns": rows[-1][-1] - tail_time,
        "before_fill": sum(u < first_fill for s, n, t, u in rows),
        "backwards": trace["backwards"],
    }


def idle(path):
    raw = path.read_bytes()
    rows = {}
    for d in map(json.loads, raw.splitlines()):
        if d["name"] not in ("U", "H"):
            continue
        smb = d["smb"]
        nfs = d["nfs"]
        require(
            nfs["verified"] and smb["digest_match"] and d["stage"] == "closed", "pilot"
        )
        require(
            all(b == (i + 1) << 20 for i, (_, _, b) in enumerate(nfs["progress"])),
            "NFS step",
        )
        require(
            smb["status"] == "bench_cutoff" and smb["observed_after_deadline_s"] > 0,
            "deadline",
        )
        rows[d["name"]] = {
            "smb_us": [round(t * 1e6) for t, b in smb["progress"]],
            "nfs_ns": [
                round((v - smb["started_at"]) * 1e9) for _, v, b in nfs["progress"]
            ],
            "origin_ns": round(
                (d["start"] + d["seconds"] - smb["duration_s"] - smb["started_at"])
                * 1e9
            ),
            "launch_bound_ns": round(
                (smb["returned_at"] - smb["started_at"] - smb["duration_s"]) * 1e9
            ),
            "retrans": d["after"]["tcp_retrans"] - d["before"]["tcp_retrans"],
        }
    return {"pin": digest(raw), "rows": rows}


def progress(row):
    t = row["smb_us"]
    a, b = max(itertools.pairwise(t), key=lambda p: p[1] - p[0])
    lo, hi = a * 1000, b * 1000
    span = row["launch_bound_ns"]
    points = row["nfs_ns"]
    origin = row["origin_ns"]
    require(
        0 <= origin <= span
        and min(abs(x - origin - y) for y in (lo, hi) for x in points) > 1000,
        "ambiguous origin",
    )
    inside = [x for x in points if lo + origin < x <= hi + origin]
    return {
        "gap_us": b - a,
        "completions": len(inside),
        "MiB_s": len(inside) * 1e6 / (b - a),
        "with_edges_ns": max(
            y - x for x, y in itertools.pairwise([lo + origin, *inside, hi + origin])
        ),
        "sampling_range": [
            sum(lo + origin < x <= hi + origin - 100000000 for x in points),
            sum(lo + origin - 100000000 < x <= hi + origin for x in points),
        ],
        "max_ns": max(y - x for x, y in itertools.pairwise(inside)),
        "certain": sum(lo + span < x <= hi for x in points),
        "possible": sum(lo < x <= hi + span for x in points),
        "retrans": row["retrans"],
    }


def window_replay():
    """Compare two candidate predictors. Exclude READ 1 and the short integrity check."""
    runs = []
    mss = 1448
    for v in (1, 2, 3):
        folder = ROOT / f"qk-window-v{v}"
        raw = (folder / "window.json.gz").read_bytes()
        manifest = json.loads((folder / "manifest.json").read_bytes())
        require(digest(raw) == manifest["attachments"]["window.json.gz"], "window hash")
        for tag, x in sorted(json.loads(gzip.decompress(raw)).items()):
            w = x["link"]["advertised_B"]
            p = 2 * mss * (w // (2 * mss))
            cut = w + p if w - p < mss else w
            rows = []
            for r in x["result"]["reads"][1:-1]:
                sizes = r["tcp_payload_B"]
                total = r["direct_tcp_B"]
                require(sum(sizes) == total == r["payload_B"] + 136, "frame")
                first = next(i for i, s in enumerate(sizes) if s < mss)
                rows.append(
                    [
                        r["payload_B"],
                        sum(sizes[: first + 1]),
                        sizes[-1],
                        (total - 1) % mss + 1,
                        (total - cut - 1) % mss + 1,
                        [z["end_B"] for z in r["short_segments"] if z["end_B"] < total],
                    ]
                )
            require(len(rows) == 9, "READ inventory")
            runs.append(
                {"batch": v, "arm": tag, "W": w, "predicted_first": cut, "rows": rows}
            )
    flat = [(row, run["predicted_first"]) for run in runs for row in run["rows"]]
    require(len(flat) == 108, "QK coverage")
    pairs = [(r["rows"][i], r["rows"][7 - i]) for r in runs for i in range(4)]
    require(all(a[:2] == b[:2] for a, b in pairs), "matched payload and cut")
    return {
        "columns": [
            "payload",
            "first_cut",
            "last",
            "predicted_continuous",
            "predicted_one_cut",
            "internal_cuts_B",
        ],
        "runs": runs,
        "same_message_pairs": len(pairs),
        "changed_last": sum(a[2] != b[2] for a, b in pairs),
        "first_hits": sum(row[1] == cut for row, cut in flat),
        "continuous_hits": sum(row[2] == row[3] for row, cut in flat),
        "one_cut_hits": sum(row[2] == row[4] for row, cut in flat),
    }


def geometry(trace):
    root = ROOT / "retrospective-v1"
    p0 = json.loads((root / "p0.json").read_bytes())["rows"]
    pop = json.loads((root / "population.json").read_bytes())["rows"]
    samples = {}
    for row in p0:
        t = row["smb"]
        q, r = divmod(t["bytes_acked"], row["negotiated_read_bytes"] + 136)
        samples[row["run_id"]] = {
            "deficit_B": 1448 * t["total_retrans"] - t["bytes_retrans"],
            "units": q,
            "controls": divmod(r, 129),
            "requests": divmod(t["bytes_received"], 169),
        }
    census = defaultdict(Counter)
    for x in pop:
        bucket = census[x["protocol"] + "-" + str(x["read_cap"])]
        if not x["continuous"]:
            bucket["excluded"] += 1
            continue
        n = x["segments"]
        d = 1448 * n - x["repeated_B"]
        bucket["continuous"] += 1
        bucket["positive"] += n > 0
        bucket["full"] += n > 0 and d == 0
        bucket["multiple"] += d > 0 and d % 64 == 0
        bucket["compatible"] += 0 < d <= 64 * n and d % 64 == 0
    obs = data("physical-94-v1/igb")["observer"]
    lo, hi = obs["delivery"][46]["range_B"]
    return {
        "p0": samples,
        "census": census,
        "tails": {str(n): (n + 136) % 1448 for n in (122880, 1048576, 8388608)},
        "only_final_360": sum(
            row == [[724 * 1448, 360]] for row in trace["short_by_read"]
        ),
        "final_360": sum(
            bool(row) and row[-1] == [724 * 1448, 360] for row in trace["short_by_read"]
        ),
        "holes_B": [
            [h["start"] - lo, h["end"] - lo, hi - h["end"]] for h in obs["holes"]
        ],
    }


def mac85(root):
    from eth06.t0_85.reduce85 import load, read

    close, origins, _ = load(root)
    out = {}
    for w in close["windows"]:
        if w["status"] != "complete" or not w["case"].startswith("tx"):
            continue
        alias, pins, _ = origins[w["id"]]
        path = w["id"] + "/guard.json"
        guard = json.loads(read(root / alias / path, pins[path]))["delta"]
        require(pins[path] == w["guard_sha256"], "guard")
        out[str(w["index"])] = {
            "pin": pins[path],
            "span_cs": guard["end_cs"] - guard["start_cs"],
            "delta": guard["mac"],
        }
    return out


def mac_comparison(obs):
    result = []
    for w in data("f6-86-v1/ack-counters")["windows"]:
        if w["status"] != "complete" or not w["case"].startswith("tx"):
            continue
        delta = obs[str(w["index"])]["delta"]
        large = delta["frames_1024_to_max_octets"]
        require(
            sum(v for k, v in delta.items() if k.startswith("frames_"))
            == delta["good_frames_received"] + delta["good_frames_sent"],
            "histogram",
        )
        tcp = [p["nas"]["delta"] for p in w["flows"]]
        sent = sum(x["data_segs_out"] for x in tcp)
        retx = sum(x["total_retrans"] for x in tcp)
        result.append(
            {
                "index": w["index"],
                "large": large,
                "sent": sent,
                "retx": retx,
                "excess_over_23040": large - 23040,
                "driver_mac_residual_B": delta["good_octets_sent"]
                - delta["tx_bytes"]
                - 66 * (delta["good_frames_sent"] - delta["tx_packets"])
                - 4 * delta["good_frames_sent"],
                "mac_minus_payload_and_70B": delta["good_octets_sent"]
                - (32 << 20)
                - sum(x["bytes_retrans"] for x in tcp)
                - 70 * sent,
            }
        )
    require(len(result) == 6, "TX coverage")
    return result


def proxy(base):
    from eth06.f6_smb.physical92 import pinned

    result = {}
    for ledger in _sources()[1]["ledger"]:
        name = ledger["id"]
        if name not in ("eth06-f6-92-d-b1-r3", "eth06-f6-92-d-b2"):
            continue
        path = base / ledger["kit"] / name
        pins = json.loads(pinned(path / "manifest.json", ledger["manifest_sha256"]))
        frames = json.loads(pinned(path / "wire.json", pins["wire.json"]))["lanes"][
            "server_to_client"
        ]["frames"]
        pair = json.loads(
            pinned(path / "endpoint-pair.json", pins["endpoint-pair.json"])
        )["rows"]
        lo, hi = [x["pc"]["tcp"]["bytes_received"] for x in pair]
        sizes = []
        for off, kind, n, _, _ in frames:
            if lo <= off < hi:
                require(off == lo + sum(sizes) and kind == "transform", "frame start")
                sizes.append(n + 56)
        require(lo + sum(sizes) == hi and sizes.count(1048712) == 49, "frame coverage")
        result[name] = {
            "sizes": sizes,
            "wire": pins["wire.json"],
            "pair": pins["endpoint-pair.json"],
        }
    require(len(result) == 2, "B1/B2")
    return result


def compare_frames(w):
    result = {}
    for name, row in w["frames"].items():
        sizes = row["sizes"]
        positions = [i for i, n in enumerate(sizes) if n == 1048712]
        n, b = w["pc_in"][row["pair"]]
        require(sum(sizes) == b, "socket coverage")
        result[name] = {
            "counts": Counter(sizes),
            "observed": n,
            "predicted": sum((s + 1447) // 1448 for s in sizes),
            "between_41_42": sizes[positions[40] + 1 : positions[41]],
        }
    return result


def report(w):
    hist = []
    for r in _sources()[0]:
        if r["pc_ooo"] is None:
            continue
        n, b = w["pc_in"][r["pins"]["endpoint-pair.json"]]
        d = r["delta"]
        hist.append(
            (
                d["total_retrans"],
                d["data_segs_out"] - n,
                d["bytes_sent"] - d["bytes_retrans"] - b,
            )
        )
    require(len(hist) == len(w["pc_in"]) == 77, "sockets")
    ram = []
    for name, group in sorted(w["ram"]["groups"].items()):
        z = sum(x["pc_segments"] for x in group)
        if name.endswith("-multi-bi"):
            z += w["ram"]["reverse_in"]
        n = sum(x["retx"] for x in group)
        dose = sum(x["MiB"] for x in group) << 20
        ram.append(
            {
                "group": name,
                "retx": n,
                "extra_packets": min(x["nic_packets"] for x in group) - z,
                "extra_B": min(x["nic_B"] for x in group) - dose - 66 * z,
                "adjusted_link_B": min(
                    x["nic_B"] - x["nas_B"] - 66 * (x["nic_packets"] - x["nas_packets"])
                    for x in group
                ),
                "max_gap_ns": max(x["gap_ns"] for x in group),
                "nic_nonzero": sorted(
                    {k for x in group for k, v in x["nic_deltas"].items() if v}
                ),
                "deficit": sum(x["nas_data"] - x["pc_data"] for x in group),
            }
        )
    by = Counter(r["group"].split("/")[0] for r in ram)
    require(
        by
        == dict(
            native=4,
            single=1,
            multi=2,
            repeat=16,
            **{"83": 5, "84": 4, "85": 6, "94": 34},
        ),
        "inventory " + str(by),
    )
    splits = {}
    for limit in (250, 500, 1000, 2000):
        splits[str(limit)] = [
            [
                sum(
                    (r["extra_packets"] > limit) == high and (r["retx"] > 0) == hit
                    for r in ram
                )
                for hit in (False, True)
            ]
            for high in (False, True)
        ]
    balance85 = Counter()
    for window in data("f6-86-v1/ack-counters")["windows"]:
        if window["status"] != "complete":
            continue
        tx = window["sender"]
        rx = "pc" if tx == "nas" else "nas"
        for pair in window["flows"]:
            a, b = pair[tx]["delta"], pair[rx]["delta"]
            balance85[window["case"][:2]] += a["data_segs_out"] - b["data_segs_in"]
    matched = defaultdict(Counter)
    for r in ram:
        flows = w["ram"]["groups"][r["group"]]
        if sum(x["MiB"] for x in flows) == 32 and sum(x["rate"] for x in flows) == 4:
            bucket = matched[
                str(len(flows)) + ("/high" if r["extra_packets"] > 500 else "/low")
            ]
            bucket["windows"] += 1
            bucket["positive"] += int(r["retx"] > 0)
    rates = {}
    for high in (True, False):
        selected = [r for r in ram if (r["extra_packets"] > 500) == high]
        observations = [x for r in selected for x in w["ram"]["groups"][r["group"]]]
        orig = sum(x["nas_data"] - x["retx"] for x in observations)
        repeats = sum(x["retx"] for x in observations)
        rates["over500" if high else "through500"] = {
            "windows": len(selected),
            "flows": len(observations),
            "estimated_original": orig,
            "retx": repeats,
            "MiB": sum(x["MiB"] for x in observations),
            "per10000": 10000 * repeats / orig,
        }
    return {
        "mac85": mac_comparison(w["mac85"]),
        "rates": rates,
        "matched": matched,
        "frames": compare_frames(w),
        "window": window_replay(),
        "geometry": geometry(w["igb"]),
        "pilot": {k: progress(v) for k, v in w["idle"]["rows"].items()},
        "deficit85": balance85,
        "schema": "eth06-retrans-v1",
        "fit_allowed": False,
        "turn85": signatures(),
        "ram": ram,
        "split_low_high_by_absent_present": splits,
        "read47": cluster(w["igb"]),
        "smb_cells": dict(Counter(f"{n > 0}/{a - n}/{b}" for n, a, b in hist)),
        "smb_totals": list(map(sum, zip(*hist))),
        "b2": [x for x in hist if x[0] == 526],
    }


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--extract":
        lab = Path(sys.argv[2])
        base = lab / "eth-06/b"
        sys.stdout.buffer.write(
            serialize(
                {
                    "mac85": mac85(base / "vendor85"),
                    "idle": idle(
                        lab.parent / "smb-191-diagnosis/run-jmm2_4gj/phases.jsonl"
                    ),
                    "pc_in": pair_balance(lab),
                    "frames": proxy(base),
                    "igb": stamp94(base),
                    "ram": windows(base),
                }
            )
        )
    elif len(sys.argv) == 1:
        witness = json.loads((PUBLIC / "witness.json").read_bytes())
        sys.stdout.buffer.write(serialize(report(witness)))
    else:
        raise SystemExit("usage: retrans [--extract LAB]")
