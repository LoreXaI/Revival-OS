# SPDX-License-Identifier: GPL-3.0-or-later
"""MEM-04 offline SMB socket evidence. No emulator or network on extraction/replay."""

import json
from collections import Counter
from hashlib import sha256, shake_256
from itertools import pairwise
from statistics import median

from sim07c.half import check, digest, guest_read

from .smb_acquire import COUNT, FIELDS, FILTER, HERE, MIB, ORDER, PROBE, WINDOW

PLAN = "593302f85df126cdbb7a2d5ea09d90e320968e23acbfa64082f7a73ef2b64d72"
ROOT = "65c00ffdad2cb00efa58563571c1eae24d9935d3dbcceafa3640c78368f345fc"
KERNEL = "2c0e1ba396acbaff5b01d05bbde7bfcb185c194026034667d1f4860631116819"
SMBD = "ae67674c9ad714cfd8704a3001b0d34bca473640d8baebaee038d3edf570f37a"


def read_case(folder, plan=PLAN):
    paths = [folder / f"{n}.json" for n in ("geometry", "result", "link", "socket")]
    frames, result, link, obs = (json.loads(p.read_bytes()) for p in paths)
    expected = json.dumps(frames, sort_keys=True, separators=(",", ":")).encode()
    check(
        result["frames_sha256"] == sha256(expected).hexdigest()
        and len(frames) == result["frame_count"],
        "capture",
    )
    shape = result["shape"]
    check(
        result["runner"] == PROBE
        and link["runner_sha256"] == FILTER
        and link["plan_sha256"] == plan
        and link["advertised_B"] == WINDOW
        and link["counters"] == {"syn": 1, "ack": shape["client_acks"]}
        and link["id"] == folder.name
        and result["mtu_B"] == 1488,
        "proxy",
    )
    check(
        all(result[k] for k in ("base_verified", "closed", "released"))
        and not result["fit_allowed"]
        and result["source_kind"] == "emulated",
        "closure",
    )
    check(
        shape["all_contiguous"]
        and not any(shape["sequence_audit"].values())
        and shape["syn"][0]["raw_window"] == WINDOW
        and shape["client_windows_B"] == {str(WINDOW): shape["client_acks"]}
        and shape["syn"][1]["advertised_mss"] == 1448
        and all(
            e["scale"] is None and not e["timestamp"] and not e["sack_permitted"]
            for e in shape["syn"]
        )
        and all(e["ip_B"] == e["tcp_B"] == 20 for e in shape["tx_data_headers"]),
        "TCP",
    )
    fixture = shake_256(b"ETH-06/QK-SMB/01").digest(COUNT * MIB + 16)
    service = result["service"]
    check(
        service["fixture_B"] == len(fixture)
        and service["sha256"] == sha256(fixture).hexdigest(),
        "synthetic input",
    )
    reads = []
    prior = 0
    for i, (n, r) in enumerate(
        zip([MIB] * COUNT + [4096], result["reads"], strict=True)
    ):
        part = fixture[i * MIB : i * MIB + n]
        check(
            (r["offset_B"], r["request_B"], r["payload_B"]) == (i * MIB, n, len(part))
            and r["sha256"] == sha256(part).hexdigest()
            and r["original_B"] == len(part) + 80
            and r["transform_B"] == len(part) + 132
            and r["direct_tcp_B"] == len(part) + 136 + 129 * r["pending"],
            "READ",
        )
        lo, hi = r["capture_index"]
        check(prior <= lo < hi <= len(frames), "ranges")
        prior = hi
        for direction in ("rx", "tx"):
            subset = [
                e
                for e in frames[lo:hi]
                if e["service"] == "smb" and e["direction"] == direction
            ]
            check(
                Counter(str(e["length"]) for e in subset) == r["frame_B"][direction],
                "L2",
            )
        # A long READ can elicit a payload-free ACK from the server before its data.
        acks = [e["seq"] for e in subset if e["length"] == 54]
        subset = [e for e in subset if e["length"] != 54]
        payload = r["tcp_payload_B"]
        check(
            [e["length"] - 54 for e in subset] == payload
            and sum(payload) == r["direct_tcp_B"],
            "TCP stream",
        )
        if i < COUNT:
            block = [e for e in frames[lo:hi] if e["seq"] not in acks]
            guest_read(block, dict(r, capture_index=[0, len(block)]), 1448)
        (request,) = [
            e
            for e in frames[lo:hi]
            if e["direction"] == "rx" and e["service"] == "smb" and e["length"] == 223
        ]
        check(not r["pending"] or payload[0] == 129, "pending isolated")
        first = subset[r["pending"]]["t_us"] - request["t_us"]
        last = subset[-1]["t_us"] - request["t_us"]
        shorts = []
        start = 0
        for j, k in enumerate(payload):
            start += k
            if k < 1448:
                s = r["short_segments"][len(shorts)]
                check(
                    (j, k, start, subset[j]["seq"])
                    == (s["ordinal"], s["size_B"], s["end_B"], s["frame_index"])
                    and s["space_after_B"] + k == s["space_before_B"]
                    and s["last_ack_index"] < s["frame_index"]
                    and frames[s["last_ack_index"]]["direction"] == "rx",
                    "short",
                )
                shorts.append([start, k])
        check(len(shorts) == len(r["short_segments"]), "short count")
        reads.append(
            {
                "pending": r["pending"],
                "elapsed_ns": r["host_bracket_ns"],
                "short": shorts,
                "frames": len(payload),
                "sha256": r["sha256"],
                "ack_only": len(acks),
                "first_us": first,
                "last_us": last,
            }
        )
    return {
        "sources": {p.name: digest(p) for p in paths},
        "pcap": result["pcap_sha256"],
        "socket": obs,
        "reads": reads,
        "service": service,
        "link": link["host_filter_ns"],
        "setup": {
            k: result[k]
            for k in ("images", "samba", "driver", "libraries", "scenario", "qk_inputs")
        },
    }


def extract(work):
    check(digest(work / "plan.md") == PLAN, "plan")
    cases = [read_case(work / f"sm{i:02}") for i in range(len(ORDER))]
    return {
        "schema": "mem04-smb-v1",
        "plan": PLAN,
        "fields": list(FIELDS),
        "observer": digest(work / "smb.so"),
        "cases": cases,
    }


def stream(r, total):
    """Reconstruct exact original segment ends from all short segments and the MSS."""
    ends = {}
    edge = 0
    for a, n in r["short"] + [[total, 0]]:
        check(
            edge <= a - n <= a <= total
            and 0 <= n < 1448
            and (a - n - edge) % 1448 == 0,
            "MSS geometry",
        )
        ends.update((k, 1448) for k in range(edge + 1448, a - n + 1, 1448))
        if n:
            ends[a] = n
        edge = a
    check(len(ends) == r["frames"] and sum(ends.values()) == total, "segments")
    return ends


def split_calls(calls, size):
    """Consume exactly one send queue entry, validating every offered suffix."""
    used = []
    left = size
    while left:
        row = next(calls, None)
        check(row and row["offer"] == left, "offered suffix")
        n = row["accepted"]
        if n < 0:
            check(n == -1 and row["errno"] == 11, "send error")
        else:
            check(0 < n <= left and row["errno"] == 0, "send amount")
            left -= n
        used.append(row)
    return used


def inspect(case, index):
    service, setup, obs = (case[k] for k in ("service", "setup", "socket"))
    arm = ORDER[index]
    check(
        obs["index"] == index
        and obs["arm"] == arm
        and obs["initial_wmem_max"] == 180224
        and obs["wmem_max"] == (180224 if arm == "P" else MIB),
        "arm",
    )
    check(
        setup["images"]["kernel"] == KERNEL
        and setup["images"]["root"] == ROOT
        and setup["samba"] == "4.22.11"
        and setup["driver"] == "8139cp"
        and service["hashes"]["smbd"] == SMBD
        and service["encrypted"]
        and service["dialect"] == "SMB3.1.1"
        and service["cap_B"] == 8 * MIB,
        "server",
    )
    calls = [dict(zip(FIELDS, c, strict=True)) for c in obs["calls"]]
    prior = 0
    for c in calls:
        check(
            0 < prior + 1 <= c["start_ns"] <= c["return_ns"]
            and c["nonblock"] == 1
            and min(c[k] for k in ("out", "nsd", "charge")) >= 0
            and c["sndbuf"] > 0,
            "sample",
        )
        prior = c["return_ns"]
        if arm != "A":
            check(c["sndbuf"] == 2 * obs["wmem_max"], "effective socket buffer")
    source = iter(calls)
    rows = []
    for r, size in zip(case["reads"], [MIB + 136] * COUNT + [152], strict=True):
        check(
            r["pending"] in (0, 1)
            and 0 <= r["first_us"] <= r["last_us"]
            and r["elapsed_ns"] > 0,
            "reply",
        )
        bias = r["pending"] * 129
        ends = stream(r, size + bias)
        if bias:
            check(ends.get(129) == 129, "interim")
            split_calls(source, bias)
        parts = split_calls(source, size)
        if size == 152:
            continue
        pos = bias
        cuts = []
        for c in parts:
            if 0 < c["accepted"] < c["offer"]:
                pos += c["accepted"]
                cuts.append({"offset": pos - bias, "segment": ends.get(pos)})
        rows.append(
            {
                "partial": len(cuts),
                "cuts": cuts,
                "attempts": len(parts),
                "eagain": sum(c["errno"] == 11 for c in parts),
                "accepted": parts[0]["accepted"],
                "sndbuf": parts[0]["sndbuf"],
                "reentry_us": sum(
                    (b["start_ns"] - a["return_ns"]) / 1000 for a, b in pairwise(parts)
                ),
                "last_B": ends[size + bias],
                "pending": r["pending"],
                "first_us": r["first_us"],
                "last_us": r["last_us"],
                "elapsed_ms": r["elapsed_ns"] / 1e6,
                "first_boundary": ends.get(bias + 65535) == 375,
                "short375": sum(n == 375 for n in ends.values()),
            }
        )
    check(next(source, None) is None, "excess sendmsg")

    def delta(k):
        return obs["end"][k] - obs["begin"][k]

    clean = all(
        delta("eth0_" + s) == 0 for s in ("rx_err", "tx_err", "rx_drop", "tx_drop")
    )
    busy = (
        sum(delta("cpu_" + s) for s in ("user", "nice", "system", "irq", "softirq"))
        * 10
    )
    duration = sum(r["elapsed_ms"] for r in rows)
    return {
        "index": index,
        "arm": arm,
        "reads": rows,
        "clean": clean,
        "busy_ms": busy,
        "elapsed_ms": duration,
        "MiB_s": COUNT * 1000 / duration,
        "p95_ms": max(r["elapsed_ms"] for r in rows),
        "first_ms": rows[0]["elapsed_ms"],
        "later_ms": duration - rows[0]["elapsed_ms"],
        "partial": sum(r["partial"] for r in rows),
        "eagain": sum(r["eagain"] for r in rows),
        "attempts": sum(r["attempts"] for r in rows),
        "calls_all": len(calls),
        "partial_later": sum(r["partial"] for r in rows[1:]),
        "max_charge": max(c["charge"] for c in calls),
        "max_nsd": max(c["nsd"] for c in calls),
        "min_sndbuf": min(c["sndbuf"] for c in calls),
        "max_sndbuf": max(c["sndbuf"] for c in calls),
        "available_KiB": delta("MemAvailable_KiB"),
        "pending": sum(r["pending"] for r in rows),
    }


def report(data):
    check(
        data["schema"] == "mem04-smb-v1"
        and data["fields"] == list(FIELDS)
        and data["plan"] == PLAN == digest(HERE / "SMB.md"),
        "schema or plan",
    )
    cases = data["cases"]
    check(len(cases) == len(ORDER), "order")
    cfg = {}
    fixture = shake_256(b"ETH-06/QK-SMB/01").digest(COUNT * MIB + 16)
    for x in cases:
        s = x["socket"]
        check(
            x["setup"] == cases[0]["setup"]
            and s["observer"] == data["observer"]
            and s["source"] == digest(HERE / "smb.c")
            and s["runner"] == digest(HERE / "smb_acquire.py"),
            "inputs",
        )
        h = x["service"]["hashes"]
        key = "auto" if s["arm"] == "A" else "fixed"
        check(
            cfg.setdefault(key, h) == h
            and h["gnutls"] == cases[0]["service"]["hashes"]["gnutls"],
            "configuration",
        )
        check(
            x["service"]["sha256"] == sha256(fixture).hexdigest()
            and x["service"]["fixture_B"] == len(fixture)
            and all(
                r["sha256"] == sha256(fixture[i * MIB : (i + 1) * MIB]).hexdigest()
                for i, r in enumerate(x["reads"])
            ),
            "content",
        )
    check(cfg["auto"] != cfg["fixed"], "configuration contrast")
    runs = [inspect(c, i) for i, c in enumerate(cases)]
    first, last = runs[1], runs[-1]
    controls = {
        "time": abs(last["elapsed_ms"] - first["elapsed_ms"])
        <= first["elapsed_ms"] * 0.05,
        "cpu": abs(last["busy_ms"] - first["busy_ms"])
        <= max(20, first["busy_ms"] * 0.1),
        "clean": first["clean"] and last["clean"],
    }
    pairs = [sorted(runs[i : i + 2], key=lambda r: r["arm"]) for i in range(2, 10, 2)]
    valid = [(a, b) for a, b in pairs if a["clean"] and b["clean"]]
    check(valid, "no complete pair")
    changes = {
        k: median(100 * (b[k] / a[k] - 1) for a, b in valid)
        for k in ("MiB_s", "elapsed_ms", "busy_ms", "first_ms", "later_ms", "p95_ms")
    }
    p95_delta = median(b["p95_ms"] - a["p95_ms"] for a, b in valid)
    wins = sum(
        b["MiB_s"] > a["MiB_s"] and b["busy_ms"] < a["busy_ms"] for a, b in valid
    )
    return {
        "runs": runs,
        "controls": controls,
        "pairs": len(valid),
        "change_pct": changes,
        "partial_wins": sum(b["partial"] < a["partial"] for a, b in valid),
        "service_wins": wins,
        "p95_delta_ms": p95_delta,
        "service_pass": all(controls.values())
        and wins >= 3
        and changes["MiB_s"] >= 5
        and changes["busy_ms"] <= -5
        and p95_delta <= max(1, 0.1 * median(a["p95_ms"] for a, b in valid)),
    }
