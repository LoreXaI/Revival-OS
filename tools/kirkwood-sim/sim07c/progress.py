# SPDX-License-Identifier: GPL-3.0-or-later
"""SIM-07C. Delivery at equal volumes, from published GET timelines only."""

import json
from hashlib import sha256
from itertools import pairwise, product

from qk01.eth06.f6_smb.physical92 import chunks
from sim07.network import MIB, ROOT
from sim07b.geometry import PIN, delivery

PLAN = "b37c830710116a066187b5ed188af987478429017a37b05ed2aa287923b4466c"
SOURCES = {
    "eth06/f6-86-v1/smb.json": PIN,
    "sim07/v1/sim07-arm926-b03.json": "94141ab3b758d889a303f7dd43b8b765a8212b3a6e71fa3fcfdac32144e7fae2",
    "sim07/v1/sim07-arm926-b04.json": "fb0dce4c351c6f8d519481ad478a9bbd8a3ebe5194f76efa93fa56d90aaaeaa4",
    "eth06/live-92-v1/rtl.json": "92d826c45482ee32ea32511086060beddca6b4a51aa51e2a961b46578d2101c5",
    "eth06/live-92-v1/virtio.json": "07189c36dadca050d175bad4a1ea11608cb6e53637a456a7c7d0684a95239f17",
    "eth06/live-92-v1/physical.json": "f7f065c93b8b6a8dbe2ff56ee8db6322b18c49e921edda8b70bd37c1200dde99",
    "eth06/physical-94-v1/igb.json": "1d6078c34372a316a8518cdf15fe6ec0ed127a357fdd3626c2422f06855e22d4",
}


def require(ok):
    if not ok:
        raise ValueError("inconsistent GET timeline or source")


def read(path):
    raw = (ROOT.parent / path).read_bytes()
    require(sha256(raw).hexdigest() == SOURCES[path])
    return json.loads(raw)


def timeline(group, name, cap, depth, duration, rows):
    """Traces contain complete cap-sized READs, with a final 1 MiB remainder."""
    require(cap in (1, 8) and len(rows) == 48 // cap + 1)
    sub, recv, sink = map(list, zip(*rows, strict=True))
    require(all(0 <= a < b < c <= duration for a, b, c in rows))
    require(all(a < b for a, b in pairwise(sub)))
    require(max(sum(a <= t < b for a, b, _ in rows) for t in sub) == depth)
    bins = chunks(cap * MIB, sink)
    gaps = [b - a for a, b in zip([0] + sink, sink)]
    reached = [sink[i // cap] for i in range(49)]
    return {
        "group": group,
        "id": name,
        "cap_MiB": cap,
        "depth": depth,
        "get_ns": duration,
        "first": {
            "submit_ns": sub[0],
            "tcp_payload_in_gap_ns": None,
            "tcp_seen_in_gap_B": None,
            "matched_pre_gro_ns": None,
            "proxy_header_ns": None,
            "proxy_drain_ns": None,
            "callback_ns": recv[0],
            "sink_ns": sink[0],
        },
        "reached_ns": reached,
        "native_gaps_ns": gaps,
        "max_between_ns": max(gaps[1:]),
        "max_including_first_ns": max(gaps),
        "worst_read": gaps.index(max(gaps)) + 1,
        "pauses_ge500": [j for j, t in enumerate(gaps, 1) if t >= 500_000_000],
        "common_8MiB": bins,
    }


def physical(group, r, observer=None):
    rows = list(zip(r["submit_ns"], r["recv_ns"], r["delivery_ns"], strict=True))
    run = timeline(
        group, r["id"], r["cap_B"] // MIB, r["peak_reads"], r["app_ns"], rows
    )
    require(run["depth"] == 1 and run["common_8MiB"] == r["common_8MiB"])
    p = r["proxy"]
    for i, ((sub, recv, sink), wait, pump, after) in enumerate(
        zip(
            rows,
            p["submit_to_header_ns"],
            p["header_to_drain_ns"],
            p["drain_to_recv_ns"],
            strict=True,
        )
    ):
        require(min(wait, pump, after) >= 0 and sub + wait + pump + after == recv)
        if i == 0:
            run["first"].update(
                proxy_header_ns=sub + wait, proxy_drain_ns=sub + wait + pump
            )
        if observer is not None:
            e = observer["delivery"][i]
            first = sub + e["until_data_ns"]
            require(
                e["read"] == i + 1
                and first + e["first_to_last_ns"] + e["last_to_sink_ns"] == sink
            )
            if i == 0:
                run["first"]["matched_pre_gro_ns"] = first
    return run


def streams():
    for r in read("eth06/f6-86-v1/smb.json")["results"]:
        if r["cap_KiB"] not in (1024, 8192):
            continue
        old = delivery(r)
        cap = r["cap_KiB"] // 1024
        require(r["submit_lengths_B"] == [cap * MIB] * (48 // cap) + [MIB])
        group = "86-qd1" if r["client_buffer_B"] else "86-default"
        run = timeline(group, r["id"], cap, old["depth"], r["duration_ns"], r["rows"])
        require(run["common_8MiB"]["full_ns"] == old["bins_8mib_ns"])
        yield run
    for boot in ("b03", "b04"):
        for r in read(f"sim07/v1/sim07-arm926-{boot}.json")["windows"]:
            run = timeline(
                boot + "-" + r["md"],
                f"{boot}-{r['index']}",
                r["read_MiB"],
                r["depth"],
                r["duration_ns"],
                r["rows"],
            )
            require(run["native_gaps_ns"] == r["delivery_gaps_ns"])
            yield run
    for nic in ("rtl", "virtio"):
        for r in read(f"eth06/live-92-v1/{nic}.json"):
            group = f"93-{nic}-" + ("qd1" if r["qd1"] else "default")
            rows = list(zip(r["submit_ns"], r["recv_ns"], r["sink_ns"], strict=True))
            run = timeline(
                group,
                f"93-{nic}-{r['slot']}",
                r["cap_MiB"],
                r["max_depth"],
                r["get_ns"],
                rows,
            )
            require(run["native_gaps_ns"] == [e["gap_ns"] for e in r["delivery"]])
            first = r["delivery"][0]
            run["first"].update(
                tcp_payload_in_gap_ns=first["first_data_ns"],
                tcp_seen_in_gap_B=first["seen_B"],
            )
            yield run
    for r in read("eth06/live-92-v1/physical.json")["admitted"]:
        yield physical("92-p4", r)
    igb = read("eth06/physical-94-v1/igb.json")
    yield physical("94-on-only", igb["windows"][1], igb["observer"])


def compare(one, eight):
    require(
        one["group"] == eight["group"] and (one["cap_MiB"], eight["cap_MiB"]) == (1, 8)
    )

    def diff(a, b):
        return [x - y for x, y in zip(a, b, strict=True)]

    delta = diff(one["reached_ns"], eight["reached_ns"])
    common = delta[7:48:8]
    return {
        "group": one["group"],
        "one": one["id"],
        "eight": eight["id"],
        "earlier_of_49": sum(x < 0 for x in delta),
        "later_of_49": sum(x > 0 for x in delta),
        "earlier_of_6": sum(x < 0 for x in common),
        "later_of_6": sum(x > 0 for x in common),
        "common_delta_ns": common,
        "first_sink_delta_ns": delta[0],
        "last_sink_delta_ns": delta[-1],
        "get_delta_ns": one["get_ns"] - eight["get_ns"],
        "max_between_delta_ns": one["max_between_ns"] - eight["max_between_ns"],
        "worst_delta_ns": one["max_including_first_ns"]
        - eight["max_including_first_ns"],
        "bin_delta_ns": diff(
            one["common_8MiB"]["full_ns"], eight["common_8MiB"]["full_ns"]
        ),
    }


def report():
    runs = list(streams())
    require(len({r["id"] for r in runs}) == len(runs) == 27)
    pairs = [
        compare(a, b)
        for a, b in product(runs, repeat=2)
        if a["group"] == b["group"] and a["cap_MiB"] < b["cap_MiB"]
    ]
    require(len(pairs) == 16)
    return {
        "plan_sha256": PLAN,
        "sources": SOURCES,
        "fit_allowed": False,
        "dose_MiB": 49,
        "runs": runs,
        "one_minus_eight": pairs,
    }
