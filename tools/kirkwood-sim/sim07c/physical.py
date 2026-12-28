# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare the new guest right-edge signature with existing receiver observations."""

import json
import sys
from bisect import bisect_left, bisect_right
from pathlib import Path

from sim07b.retrans import PUBLIC, digest

from .bridge import check
from .credit import scale


def extract(base):
    from eth06.peer92.decode import decode
    from eth06.sequence import _distance, _options

    case = base / "f6-p4-peer-diagnostic/eth06-f6-92-p4-igb-01"
    src = json.loads((PUBLIC.parents[1] / "eth06/physical-94-v1/igb.json").read_bytes())
    raw = (case / "capture.bin").read_bytes()
    check(digest(raw) == src["capture_sha256"], "capture")
    meta = (case / "on-observer.json").read_bytes()
    capture = json.loads(meta)["capture"]
    packets, timers = decode(raw, capture, capture["stopped"]["client_port"])
    syn = [p for p in packets if p["flags"] & 2]
    check(not timers and [p["kind"] for p in syn] == [2, 1], "SYN")
    shifts = [scale(bytes.fromhex(r["opts"])) for r in syn]
    check(None not in shifts, "unscaled")
    origin = syn[1]["seq"] + 1
    rx = [
        (p["ns"], _distance(p["seq"], origin), p["length"])
        for p in packets
        if p["kind"] == 1 and p["length"]
    ]
    check(len(rx) == src["observer"]["data_events"], "data")
    acks = [p for p in packets if p["kind"] == 2 and p["flags"] & 16]
    dates = [p["ns"] for p in acks]
    check(len(acks) == src["observer"]["ack_win_raw"]["n"], "acks")
    reads = []
    for row in src["observer"]["delivery"]:
        lo, hi = row["range_B"]
        parts = [p for p in rx if lo <= p[1] < hi]
        check(sum(p[2] for p in parts) == hi - lo == 1048712, "READ")
        t0 = parts[0][0]
        last = parts[-1][0]
        i = bisect_left(dates, t0) - 1
        j = bisect_right(dates, last)
        check(i >= 0, "prior ACK")
        samples = []
        for p in acks[i:j]:
            sacks = _options(bytes.fromhex(p["opts"]), p["flags"])[1]
            samples.append(
                [
                    p["ns"] - t0,
                    _distance(p["ack"], origin) - lo,
                    p["win"],
                    [
                        [_distance(a, origin) - lo, _distance(b, origin) - lo]
                        for a, b in sacks
                    ],
                    p["flags"],
                    p["length"],
                ]
            )
        reads.append({"read": row["read"], "duration_ns": last - t0, "acks": samples})
    fields = [
        "snd_cwnd",
        "segs_in",
        "segs_out",
        "total_rto_time",
        "total_rto_recoveries",
        "rto",
        "snd_mss",
        "data_segs_out",
        "snd_wnd",
        "rwnd_limited",
        "sndbuf_limited",
        "busy_time",
        "total_retrans",
        "total_rto",
        "dsack_dups",
        "reord_seen",
        "unacked",
    ]
    pairs = {}
    for name, pins in json.loads((PUBLIC / "witness.json").read_bytes())[
        "frames"
    ].items():
        buf = (base / "f6-p4-app-r3" / name / "endpoint-pair.json").read_bytes()
        check(digest(buf) == pins["pair"], "pair")
        pairs[name] = {
            "sha256": pins["pair"],
            "samples": [
                {
                    **{k: x["nas"]["tcp"][k] for k in fields},
                    "pc_rcv_wnd": x["pc"]["tcp"]["rcv_wnd"],
                    "pc_segs_in": x["pc"]["tcp"]["segs_in"],
                    "pc_segs_out": x["pc"]["tcp"]["segs_out"],
                    "pc_data_segs_in": x["pc"]["tcp"]["data_segs_in"],
                }
                for x in json.loads(buf)["rows"]
            ],
        }
    return {
        "capture": digest(raw),
        "observer": digest(meta),
        "shifts": shifts,
        "reads": reads,
        "pairs": pairs,
    }


def report(w):
    check([x["read"] for x in w["reads"]] == list(range(1, 50)), "READ order")
    shift = w["shifts"][0]
    out = []
    for row in w["reads"]:
        acks = row["acks"]
        check(
            acks[0][0] < 0 and all(0 <= a[0] <= row["duration_ns"] for a in acks[1:]),
            "time",
        )
        right = [ack + (window << shift) for _, ack, window, _, _, _ in acks]
        pure = [x for x, a in zip(right, acks, strict=True) if a[4:] == [16, 0]]
        out.append(
            {
                "read": row["read"],
                "n": len(acks),
                "first_right": right[0],
                "min_right": min(right),
                "pure_acks": len(pure),
                "min_right_pure": min(pure, default=None),
                "min_window": min(a[2] for a in acks) << shift,
                "min_margin": min(right) - 1048712,
                "sacks": sum(bool(a[3]) for a in acks),
            }
        )
    return {
        "reads": out,
        "full_credit": sum(x["min_margin"] >= 0 for x in out),
        "pairs": w["pairs"],
    }


if __name__ == "__main__":
    print(json.dumps(extract(Path(sys.argv[1])), sort_keys=True, separators=(",", ":")))
