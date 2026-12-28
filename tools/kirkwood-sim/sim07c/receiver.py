# SPDX-License-Identifier: GPL-3.0-or-later
"""SIM-07C. Sealed receiver evidence and an isolated ACK timing model."""

import csv
import json
from collections import Counter, defaultdict
from hashlib import sha256
from statistics import median

from qk01.eth06.sustained import require
from sim07.tcp import PINS as TCP_PINS
from sim07.tcp import ROOT, data
from sim07b import chronology
from sim07b.tcp import STEP, rx_event

PINS = {
    "flows83-v1/flows.csv": "8f578f6e5b872e469f9309780e55fe1c07ffdfd1105d8941f4b00c5f98b4f1c9",
    "turn84-v1/plateau-84a.json": "8c4850469e741d21153e5bb8f485e41840cfc709a7f7664f181730ec1e6bf065",
    "f6-86-v1/native.json": "d6e4d460b947c520e966bd160ffa9d30bd81b6606d2a59826c5dc026c2692b1e",
    "f6-86-v1/guest.json": "e1abaf159a329313994445859db0275727173c0bd7d38d0b967bd6918644be0c",
    "char-94-v1/flows.json": "811544992a033988d1f7066ab77ab45b4c0c83b4774f850601cdb7895d235e88",
    "qk-tcp-v1/condition01.json": "0123f683ced5d9dd3d1e948f17aec80d7171b73e2634e2da0ea847059f5324fe",
    **{
        k + ".json": TCP_PINS[k]
        for k in ("f6-86-v1/block189", "live-92-v1/audit", "turn84-v1/ladder-84")
    },
}


def read(name):
    raw = (ROOT / name).read_bytes()
    require(sha256(raw).hexdigest() == PINS[name], name)
    if name.endswith(".csv"):
        return list(csv.DictReader(raw.decode().splitlines()))
    return json.loads(raw)


def physical():
    """Aggregate only within a campaign, phase, NAS direction and port."""
    rows = defaultdict(Counter)

    def add(batch, port, role, size, n, b, dsack, rto, original):
        require(
            role in ("rx", "tx") and port in ("ge0", "ge1") and original > 0, "flow"
        )
        deficit = 1448 * n - b
        rows[f"{batch}/{port}/{role}"].update(
            flows=1,
            MiB=size,
            estimated_original=original,
            retrans=n,
            retrans_B=b,
            dsack=dsack,
            rto=rto,
            positive=int(n > 0),
            compatible_only_376=int(n > 0 and b == n * 376),
            incompatible_mix=int(
                not (0 <= deficit <= 1072 * n and deficit % 1072 == 0)
            ),
        )

    for w in read("flows83-v1/flows.csv"):
        add(
            "83",
            w["nas_port"],
            w["nas_direction"],
            int(w["size_B"]) >> 20,
            *(
                int(w[k])
                for k in (
                    "retrans",
                    "retrans_B",
                    "dsack",
                    "rto",
                    "original_data_segments",
                )
            ),
        )
    for name in ("ladder-84", "plateau-84a"):
        for w in read(f"turn84-v1/{name}.json")["rows"]:
            if name == "ladder-84":
                batch = "84-paced" if w["offer_MiB_s"] else "84-free"
            else:
                batch = "84a-dual" if "-dual-" in w["id"] else "84a-solo"
            t = w["tx"]["tcp"]
            n = t["total_retrans"]
            add(
                batch,
                w["port"],
                w["role"],
                w["size_B"] >> 20,
                n,
                t["bytes_retrans"],
                t["dsack_dups"],
                t["total_rto"],
                t["data_segs_out"] - n,
            )
            rows[f"{batch}/{w['port']}/{w['role']}"]["S"] += (
                t["data_segs_out"] - w["rx"]["tcp"]["data_segs_in"]
            )
    records = read("char-94-v1/flows.json")
    require(
        [w["position"] for w in records]
        == [i for i in range(1, 53) if i not in (7, 28, 49, 50)],
        "94 exclusions",
    )
    for w in records:
        i = w["position"]
        batch = "94-cost" if i <= 29 else "94-off" if i <= 48 else "94-path"
        require(i <= 29 or w["mode"] == [0, 0], "probes")
        for f in w["flows"]:
            t = f["tx_socket"]
            n = t["total_retrans"]
            port = "ge" + str(f["port"])
            add(
                batch,
                port,
                f["role"],
                w["MiB"],
                n,
                t["bytes_retrans"],
                t["dsack_dups"],
                t["total_rto"],
                t["data_segs_out"] - n,
            )
            rows[f"{batch}/{port}/{f['role']}"]["S"] += (
                t["data_segs_out"] - f["rx_socket"]["data_segs_in"]
            )
    return dict(rows)


def local():
    chronology.report()  # verify pins and reconcile 512 intervals with ACK85
    rows = json.loads(chronology.FILE.read_bytes())["rows"]
    anchor = data("f6-86-v1/block189")
    _, tail, end, ack, advance, polls = rows[188]
    duplicate = next(
        e["offset_ns"]
        for e in anchor["timeline"]
        if e["kind"] == "rx" and e["offset_ns"] > 0
    )
    require(
        advance == 59744
        and polls == 3
        and ack - tail == anchor["sample"]["lag_ns"]
        and end - tail < duplicate < ack - tail,
        "189",
    )
    controls = [
        r for i, r in enumerate(rows, 1) if i != 189 and r[4:] == [advance, polls]
    ]
    return {
        "post_poll_ns": ack - end,
        "poll_to_copy_ns": duplicate + tail - end,
        "copy_to_ack_ns": ack - tail - duplicate,
        "same_advance_polls": len(controls),
        "burst_ge_189": sum(b - a >= tail - rows[188][0] for a, b, *_ in controls),
        "poll_remainder_ge_189": sum(c - b >= end - tail for _, b, c, *_ in controls),
        "both_ge_189": sum(
            b - a >= tail - rows[188][0] and c - b >= end - tail
            for a, b, c, *_ in controls
        ),
        "max_control_post_poll_ns": max(d - c for _, _, c, d, *_ in controls),
        "all_other_max_ack_ns": max(
            d - b for i, (_, b, _, d, *_) in enumerate(rows, 1) if i != 189
        ),
    }


def reader_cases():
    """Preserve the timer observer and held ACKs as separate treatments."""
    cases = []
    for i, c in enumerate(read("f6-86-v1/native.json")["rows"], 1):
        wire = c["events"]
        tail = next(e["ns"] for e in wire if e.get("end") == 65536)
        cover = next(e for e in wire if e.get("ack") == 65536)
        cases.append(
            {
                "origin": "ARM",
                "id": i,
                "prefix": c["prefix_B"],
                "read_now": c["reader"] == "immediate",
                "observer": c["timer_snapshot"] is not None,
                "held": False,
                "lag_ns": cover["ns"] - tail,
                "acks_before_end": [
                    e["ack"] for e in wire if 0 < e.get("ack", 0) < 65536
                ],
                "dsack_first": cover["dsack"],
                "retx": c["tx_socket"]["delta"]["total_retrans"],
            }
        )
    for c in data("live-92-v1/audit")["cases"]:
        cover = next(e for e in c["transcript"] if e.get("ack") == 65536)
        arm = c.get("tail_arm")
        cases.append(
            {
                "origin": "Ryzen",
                "id": c["index"],
                "prefix": c["prefix_B"],
                "read_now": c["immediate"],
                "observer": c["phase"] == "ON",
                "held": bool(c["hold_ns"]),
                "lag_ns": c["first_tail_to_ack_ns"],
                "acks_before_end": c["acks_before_end"],
                "dsack_first": cover["dsack"],
                "retx": c["delta"]["total_retrans"],
                "arm_ticks": arm and arm["expiry_delta_ticks"],
                "fires": c.get("fires"),
            }
        )
    summary = {}
    for origin in ("ARM", "Ryzen"):
        for now in (True, False):
            group = [
                c
                for c in cases
                if c["origin"] == origin
                and c["prefix"] == 5792
                and c["read_now"] == now
                and not c["held"]
            ]
            summary[f"{origin}/{'now' if now else 'deferred'}"] = {
                "n": len(group),
                "median_ns": median(c["lag_ns"] for c in group),
                "retx": sum(c["retx"] for c in group),
            }
    return {"cases": cases, "prefix5792_without_hold": summary}


def interventions():
    injection = Counter()
    for r in read("f6-86-v1/guest.json")["rows"]:
        if not r["eligible"] or r["mode"] != "early":
            continue
        ack = r["covering_acks"][0]
        require(ack["ns"] != r["injected_ns"], "tie")
        injection["copy_first" if r["injected_ns"] < ack["ns"] else "ack_first"] += 1
        injection["dsack_first"] += int(ack["exact_tail_dsack"])
        injection["old_sent"] += r["counters"]["TCPDSACKOldSent"]
    bridge = []
    for r in read("qk-tcp-v1/condition01.json")["rows"]:
        if r["case"]["size"] != 65536:
            continue
        i = r["case"]["source"]
        sender = r["results"][i]
        require(r["trace"]["unique_B"] == 12 * 65536, "dose")
        bridge.append(
            {
                "side": i,
                "mode": r["case"]["mode"],
                "drop": r["link"]["dropped_frames"],
                "repeated": r["trace"]["overlap_sample"],
                "dsack": sender["dsack_dups"],
                "probe_host": sender["global_loss_probes"],
            }
        )
    return {"early_injected": injection, "bridge64": bridge}


def race(*, reader, gro=50, release=0, backlog=0, reverse=200, partial=None):
    """Microseconds since tail send. Ideal sender of SIM-07B, 42 pending."""
    require(
        min(reader, gro, release, backlog, reverse) >= 0
        and (partial is None or partial >= 0),
        "time",
    )
    # Synthetic forward path 100 us. Receiver can act only after TCP accepts data.
    accepted = max(100 + gro, release) + backlog
    natural = min(accepted + 40000, max(reader, accepted) + 50)
    deadline = 4000
    partial_applied = None if partial is None else partial + reverse
    # An intermediate ACK leaving only the tail, if applied before the first deadline.
    rearmed = partial_applied is not None and partial_applied < min(
        deadline, natural + reverse
    )
    if rearmed:
        deadline = partial_applied + 200000
    require(natural + reverse != deadline and partial_applied != 4000, "timer tie")
    repeat = deadline < min(natural + reverse, STEP)
    copy_ack = max(deadline + 100, accepted) + 50 if repeat else None
    first = min(natural, copy_ack) if repeat else natural
    cause = "natural"
    if repeat and copy_ack <= natural:
        cause = "copy" if copy_ack < natural else "tie"
    return {
        "accepted_us": accepted,
        "read_us": max(reader, accepted),
        "ack_at_sender_us": first + reverse,
        "natural_us": natural,
        "expiry_us": deadline,
        "rearmed": rearmed,
        "repeat_before_next_write": repeat,
        "covered_before_next_write": first + reverse < STEP,
        "copy_ack_us": copy_ack,
        "first_ack_us": first,
        "first_path": cause,
        "advance_us": natural - first,
    }


def contrasts():
    profiles = {
        "reader_only": {},
        "gro": {"gro": 4200},
        "owner": {"release": 4300},
        "backlog": {"backlog": 4150},
        "reverse": {"reverse": 4100},
        "one_left": {"partial": 100},
        "late_partial": {"partial": 3900},
    }
    return {
        name: {
            str(r): race(reader=r, **kw)
            for r in (0, 950, 3900, 4080, 4100, 6000, 45000)
        }
        for name, kw in profiles.items()
    }


def report():
    require(
        race(reader=950)["repeat_before_next_write"] == rx_event(0)["repeat"],
        "baseline",
    )
    return {
        "schema": "sim07c-receiver-v1",
        "fit_allowed": False,
        "sources": {
            **PINS,
            "sim07/v2/rx-clock.json": chronology.PIN,
            "t0-85-v1/ack.json": chronology.ACK,
        },
        "physical": physical(),
        "local189": local(),
        "guest": reader_cases(),
        "controls": interventions(),
        "synthetic_us": contrasts(),
    }
