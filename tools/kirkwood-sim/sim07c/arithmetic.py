# SPDX-License-Identifier: GPL-3.0-or-later
"""Post-hoc divisibility checks. Never treat a segment over a gap as a new hole."""

import json

from sim07b.retrans import PUBLIC

from .bridge import check


def report(groups):
    root = PUBLIC.parents[1] / "eth06"
    history = json.loads((root / "live-92-v1/history.json").read_bytes())["rows"]
    mem = json.loads((root / "retrospective-v1/mem03.json").read_bytes())["batches"]

    def describe(retx, ooo, rto):
        return {
            "retrans": retx,
            "ooo": ooo,
            "rto": rto,
            "ratio_minus_timer": None if not ooo or rto is None else (retx - rto) / ooo,
            "identity": None if not ooo or rto is None else retx == 15 * ooo + rto,
        }

    observations = [
        dict(
            source=x["source"],
            **describe(
                x["delta"]["total_retrans"], x["pc_ooo"], x["delta"]["total_rto"]
            ),
        )
        for x in history
        if x["delta"]["total_retrans"]
    ]
    subset = [
        dict(
            id=x["id"],
            deficit=x["total_retrans"] * 1448 - x["bytes_retrans"],
            **describe(x["total_retrans"], x["peer_ooo"], x["total_rto"]),
        )
        for b in mem
        for x in b["windows"]
        if x["total_retrans"]
    ]
    check(
        [x["retrans"] for x in observations[: len(subset)]]
        == [x["retrans"] for x in subset],
        "MEM overlap",
    )
    experiments = [
        dict(
            name=x["scenario"],
            source=x["source"],
            **describe(x["retx"], x["ooo"], x["rto"]),
        )
        for g in groups["series"]
        for x in g["rows"]
        if x["clean"] and x["retx"]
    ]

    def controls(records):
        return {
            str(k): sum(x["retrans"] % k == 0 for x in records) for k in range(10, 21)
        }

    peers = [x for x in observations if x["identity"] is not None]
    return {
        "sockets": observations,
        "mem": subset,
        "pressure": experiments,
        "positive_by_divisor": {
            "mem": controls(subset),
            "sockets": controls(observations),
        },
        "bilateral": len(peers),
        "hits": sum(x["identity"] for x in peers),
        "ratios_above_one": sum(x["ratio_minus_timer"] > 1 for x in peers),
        "neighbors": [
            [m, 65536 // m, 65536 % m, 15 * m, 16 * m] for m in (1448, 1200, 1024)
        ],
    }
