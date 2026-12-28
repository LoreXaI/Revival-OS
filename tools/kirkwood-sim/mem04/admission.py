# SPDX-License-Identifier: GPL-3.0-or-later
"""Conditional staircase for the FIRST nonblocking call only, on a fresh socket."""

from unittest.mock import patch

from . import boundary, budget, lowat, transfer
from .transfer import HERE, check

PEERS = ((40000, 1448), (56000, 1280), (64000, 1408), (40000, 1280), (64000, 1448))


def stairs(mss, window, length, cwnd=10, splits=2):
    goal = mss * (window // (2 * mss))
    check(goal > cwnd * mss > 0 and length > 0 and splits > 0, "domain")
    j = 1
    while (x := cwnd * mss + j * goal) < length:
        q = x + (splits + j) * 768
        yield x, q, q + 2 - q % 2
        j += 1


def predict(mss, window, length, limit):
    return next((x for x, q, _ in stairs(mss, window, length) if q >= limit), length)


def plan():
    rows = []
    for clamp, m in PEERS:
        w = 1448 * (clamp // 1448)
        x = next(stairs(m, w, 131072))[0]
        for size in (x - 1, x + 1, 65536, 131072, 1048712):
            steps = list(stairs(m, w, max(size, x + 1)))
            for j in range(3) if size == 131072 else [-1] if size > 131072 else [0]:
                a, q, _ = steps[j]
                for delta in (0, 2):
                    rows.append(
                        {
                            "source": 0,
                            "size": size,
                            "count": 4,
                            "writes": 1,
                            "rate": 0,
                            "wire_mbps": 100,
                            "pause_ms": len(rows) + 1,
                            "clamp": clamp,
                            "mss": m,
                            "window": w,
                            "arm": str(q + delta),
                            "step": steps.index(steps[j]) + 1,
                            "offset": a,
                            "delta": delta,
                        }
                    )
    return [dict(rows[0], pause_ms=0)] + rows


def instrument():
    src = budget.instrument()
    settings = ",".join(
        f"{{{int(d['arm'])},{d['clamp']},{d['mss'] + 12}}}" for d in plan()
    )
    a = src.index("    CHECK(!load")
    b = src.index("    if(tx) configure", a)
    src = (
        src[:a]
        + """    static const unsigned params[][3]={"""
        + settings
        + """};
    CHECK(idx<sizeof(params)/sizeof(params[0]) && !load && !rate && writes==1 && count==4 && size<=BLOCK);
    unsigned profile=2,start=original[1],target=params[idx][0],requested=target/2;
    unsigned mss=params[idx][2],lowat=0;
"""
        + src[b:]
    )
    return src.replace(
        "unsigned clamp=49152;", "unsigned clamp=params[idx][1];"
    ).replace("if(!tx && profile>=8)", "if(!tx)")


def acquire(lab, work):
    from sim07c.guest import run

    src = instrument()
    with (
        patch.multiple(lowat, plan=plan, instrument=lambda: src, EXTRA=budget.FIELDS),
        patch.object(transfer, "EXTRA", []),
        patch.object(run, "summary", boundary.capture),
    ):
        lowat.acquire(lab, work, plan_file=HERE / "MAP.md")


def extract(work):
    return budget.extract(work, ("admission",))["admission"]


def report(data):
    from hashlib import sha256
    from statistics import median

    from .transfer import digest

    src = data["sources"]
    check(
        src["plan"] == digest(HERE / "MAP.md")
        and src["eth06/qk_tcp/endpoint.c"] == sha256(instrument().encode()).hexdigest(),
        "source",
    )
    observations = []
    for d, cfg in zip(data["rows"], plan(), strict=True):
        check(d["case"] == cfg, "plan")
        t, r = d["results"]
        m, w, length, s = cfg["mss"], cfg["window"], cfg["size"], int(cfg["arm"])
        check(
            t["begin_snd"] == s == t["target"] == t["final_snd"]
            and t["lowat"] == 0
            and t["begin_cwnd"] == 10,
            "socket",
        )
        check(
            t["mss_start"] == t["mss_end"] == m
            and d["trace"]["unique_B"] == length * 4
            and not d["link"]["dropped_frames"]
            and t["syscalls"] == 4 + t["partial"]
            and t["final_queued"] == 0,
            "delivery",
        )
        check(
            not any(
                p[k]
                for p in (t, r)
                for k in ("rx_dropped", "rx_errors", "rx_missed", "rx_fifo")
            ),
            "nic",
        )
        pred = predict(m, w, length, s)
        observations.append(
            {
                "mss": m,
                "planned_w": w,
                "observed_w": t["begin_window"],
                "size": length,
                "budget": s,
                "delta": cfg["delta"],
                "j": cfg["step"],
                "pred": pred,
                "actual": t["firstbytes"],
                "poll_offset": t["prior_bytes"],
                "partial": t["partial"],
                "polls": t["polls"],
                "peak": t["peak"],
                "calls": t["syscalls"] + t["polls"],
                "cpu_ms_MiB": t["cpu_ns"] * 1048576 / (1e6 * length * 4),
                "drain_ms": t["drain"] / 1e6,
                "MiB_s": length * 4e9 / (1048576 * r["elapsed_ns"]),
                "retrans": t["retrans"],
            }
        )
    comparisons = {}
    for label, lo, hi in (("short", 0, 131072), ("long", 131072, 1048712)):
        rows = [x for x in observations[1:] if lo < x["size"] <= hi]
        pairs = list(zip(rows[::2], rows[1::2], strict=True))
        check(
            all(
                (a["mss"], a["size"], a["planned_w"], a["budget"] + 2)
                == (b["mss"], b["size"], b["planned_w"], b["budget"])
                for a, b in pairs
            ),
            "pair",
        )
        comparisons[label] = {
            "n": len(rows),
            "hits": sum(x["pred"] == x["actual"] for x in rows),
            "shifted": sum(b["actual"] > a["actual"] for a, b in pairs),
            "predicted_shifts": sum(b["pred"] > a["pred"] for a, b in pairs),
            "fewer_calls": sum(b["calls"] < a["calls"] for a, b in pairs),
            "fewer_polls": sum(b["polls"] < a["polls"] for a, b in pairs),
            "delta": {
                k: median(b[k] - a[k] for a, b in pairs)
                for k in (
                    "peak",
                    "polls",
                    "calls",
                    "partial",
                    "cpu_ms_MiB",
                    "MiB_s",
                    "drain_ms",
                )
            },
        }
    return {
        "observed": observations,
        "comparisons": comparisons,
        "levels": [
            {"mss": m, "window": w, "thresholds": list(stairs(m, w, 1048712))}
            for clamp, m in PEERS
            for w in [1448 * (clamp // 1448)]
        ],
    }
