# SPDX-License-Identifier: GPL-3.0-or-later
"""Automatic vs fixed budget, first writable boundary and full-message drain."""

import json
from hashlib import sha256
from unittest.mock import patch

from . import boundary, lowat, transfer
from .transfer import HERE, check, digest

FIELDS = (
    transfer.CLOCK
    + [f"d{i}" for i in range(4)]
    + [
        "drain",
        "cpu_ns",
        "first_return",
        "partial",
        "polls",
        "peak",
        "prior_bytes",
        "firstbytes",
        "under",
        "over",
        "prior",
        "start",
        "minimum",
        "auto",
        "maximum",
        "top",
        "initial",
        "lowat",
        "target",
    ]
    + [
        row + "_" + col
        for row in ("begin", "part", "stop", "resume", "final")
        for col in ("snd", "queued", "notsent", "cwnd", "unacked", "window", "alloc")
    ]
)
ARMS = ("auto", "64", "128", "256", "512", "1024", "2048", "start256", "start2048")


def plan():
    rows = []

    def add(i, j, r):
        rows.append(
            {
                "source": 0,
                "size": 1048712 if i < 2 else 65536,
                "count": 4,
                "writes": 1,
                "rate": 0,
                "wire_mbps": 100,
                "pause_ms": i * 9 + j,
                "rotation": r,
                "mss": 1448 if i < 2 else (1448, 1200, 1360)[(i - 2) % 3],
                "arm": ARMS[j],
            }
        )

    for i in range(2, 11):
        for j in (0, 1, 6):
            add(i, j, 0)
    for i in (0, 1):
        for r in range(6):
            order = list(range(9)) if r <= 2 else [4, 2, 6, 0, 3, 7, 1, 8, 5]
            if r % 2 == 0:
                order.reverse()
            for j in [0] if r in (0, 5) else order:
                add(i, j, r)
    return rows


def instrument():
    src = transfer.instrument()
    clocks = src[
        src.index("static void clock_row") : src.index("static void transfer(")
    ]
    return (
        src[: src.index("static unsigned char expected")]
        + clocks
        + (HERE / "budget.c").read_text()
        + src[src.index("int main(") :].replace(
            "setup(side);", "setup(side); setup_budget(side);"
        )
    )


def acquire(lab, work):
    from sim07c.guest import run

    src = instrument()
    with (
        patch.multiple(lowat, plan=plan, instrument=lambda: src, EXTRA=FIELDS),
        patch.object(transfer, "EXTRA", []),
        patch.object(run, "summary", boundary.capture),
    ):
        lowat.acquire(lab, work, plan_file=HERE / "BUDGET.md")


def extract(root, names=("budget", "step", "loop")):
    data = {}
    for name in names:
        path = root / name
        src = path / "guest.jsonl"
        rows = []
        for line in src.read_bytes().splitlines():
            d = json.loads(line)
            t = d["results"][0]
            m = t["mss_start"]
            edge = dups = 0
            short = []
            for _, a, b, n, _ in d["trace"].pop("segments"):
                check(
                    0 <= a < b and b - a <= m and a <= edge and n == min(edge, b) - a,
                    "tcp",
                )
                edge = max(edge, b)
                dups += n
                if b - a < m or n:
                    short.append([a, b, n])
            check(edge == d["trace"]["unique_B"] and dups == t["retrans_B"], "coverage")
            d["trace"].update(short_or_dup=short)
            rows.append(d)
        data[name] = {
            "rows": rows,
            "origin": digest(src),
            "sources": json.loads((path / "sources.json").read_bytes()),
        }
    return data


def row(d, light):
    from itertools import pairwise

    t, r = d["results"]
    cfg = d["case"]
    m = cfg["mss"]
    size = cfg["size"]
    tx = t["target"]
    arm = cfg["arm"]
    short = size == 65536
    check(
        tx
        == (
            2097152
            if arm == "bounded"
            else 0
            if not arm.isdecimal()
            else int(arm) * (1 if short and light else 1024)
        ),
        "budget",
    )
    check(
        t["begin_snd"] == (tx or max(t["start"], 44800))
        and t["prior"] == (tx or t["start"])
        and (not tx or t["final_snd"] == tx),
        "effective",
    )
    check(
        t["mss_start"] == t["mss_end"] == m
        and d["trace"]["unique_B"] == size * 4
        and not d["link"]["dropped_frames"]
        and (
            t["syscalls"] == 4 + t["partial"]
            if arm != "bounded"
            else t["syscalls"] >= 20 and t["syscalls"] - t["partial"] <= 20
        ),
        "transfer",
    )
    check(t["lowat"] == (16384 if 5 <= cfg["pause_ms"] // 9 <= 7 else 0), "lowat")
    check(
        t["start"] == ({"start256": 262144, "start2048": 2097152}.get(arm, t["auto"])),
        "sender",
    )
    for p in (t, r):
        stamps = (
            [p["first_return"]]
            + [p[f"d{j}"] for j in range(4)]
            + [p["elapsed_ns"], p["drain"]]
        )
        check(0 < stamps[0] and sorted(stamps) == stamps, "monotone")

    def busy(p):
        return sum(p[k] for k in ("user", "nice", "system", "irq", "softirq")) * 10

    clean = not any(
        p[k]
        for p in (t, r)
        for k in ("rx_dropped", "rx_errors", "rx_missed", "rx_fifo")
    )
    if short:
        g = t["begin_window"] // (2 * m) * m
        first = m * t["begin_cwnd"] + g
        w = first + 2304
        while first < size and w < t["begin_snd"] and not t["lowat"]:
            first += g
            w += g + 768
        return {
            "mss": m,
            "goal": g,
            "first": t["firstbytes"],
            "predicted": min(first, size),
            "charge": w,
            "observed": t["part_queued"],
            "arm": arm,
            "clean": clean,
        }
    gaps = [b - a for a, b in pairwise([0] + [r[f"d{i}"] for i in range(4)])]
    o = {
        "arm": arm,
        "rotation": cfg["rotation"],
        "profile": "ready" if cfg["pause_ms"] < 9 else "paused",
        "clean": clean,
        "rx_ms": r["elapsed_ns"] / 1e6,
        "tx_ms": t["elapsed_ns"] / 1e6,
        "drain_ms": t["drain"] / 1e6,
        "tail_ms": (t["drain"] - t["elapsed_ns"]) / 1e6,
        "tx_task_ms": t["cpu_ns"] / 1e6,
        "tx_busy_ms": busy(t),
        "rx_task_ms": r["cpu_ns"] / 1e6,
        "rx_busy_ms": busy(r),
        "MiB_s": 4e9 / r["elapsed_ns"],
        "first_ms": r["first_return"] / 1e6,
        "first_message_ms": r["d0"] / 1e6,
        "p95_ms": max(gaps) / 1e6,
        "attempts": t["syscalls"] + t["polls"],
        "partial": t["partial"],
        "polls": t["polls"],
        "firstbytes": t["firstbytes"],
        "final_snd": t["final_snd"],
        "after": t["final_queued"],
        "retrans": t["retrans"],
        "dsack": t["dsack_dups"],
        "probes": t["global_loss_probes"],
    }
    if "maxcall" in t:
        delays = [t[f"delay{i}"] for i in range(24)]
        check(
            t["maxcall"] > 0
            and all(
                0 <= v <= t["drain"] - (i + 1) * 10000000 for i, v in enumerate(delays)
            ),
            "timers",
        )
        o.update(
            max_call_ms=t["maxcall"] / 1e6,
            other_p95_ms=sorted(delays)[22] / 1e6,
            other_max_ms=max(delays) / 1e6,
        )
    if not light:
        o.update(peak=t["peak"], under=t["under"], over=t["over"])
    return o


def report(data):
    from statistics import median

    from . import loop, step, transport

    out = {}
    for name in ("budget", "step", "loop"):
        group = data[name]
        src = group["sources"]
        light = name != "budget"
        mod = {"loop": loop, "step": step}.get(name)
        check(
            src["plan"] == digest(HERE / (name.upper() + ".md"))
            and src["eth06/qk_tcp/endpoint.c"]
            == sha256((mod.instrument() if mod else instrument()).encode()).hexdigest(),
            "provenance",
        )
        check(
            [d["case"] for d in group["rows"]] == (mod.plan() if mod else plan()),
            "order",
        )
        rows = [row(d, light) for d in group["rows"]]
        first = [r for r in rows if "predicted" in r]
        profiles = {}
        for p in ("ready",) if name == "loop" else ("ready", "paused"):
            block = [r for r in rows if r.get("profile") == p]
            profiles[p] = transport.compare("budget", block, "auto")
            for arm, stats in profiles[p]["arms"].items():
                if name == "loop":
                    refs = {
                        r["rotation"]: r["other_p95_ms"]
                        for r in block[1:-1]
                        if r["arm"] == "auto"
                    }
                    delta = median(
                        r["other_p95_ms"] - refs[r["rotation"]]
                        for r in block[1:-1]
                        if r["arm"] == arm
                    )
                    stats["other_delta_ms"] = delta
                    stats["service_pass"] &= delta <= max(
                        1, median(refs.values()) * 0.10
                    )
                stats["one_call"] = sum(
                    r["firstbytes"] == 1048712 and r["clean"]
                    for r in block[1:-1]
                    if r["arm"] == arm
                )
        out[name] = {
            "rows": rows,
            "correct": sum(r["first"] == r["predicted"] for r in first),
            "n": len(first),
            "profiles": profiles,
        }
    return out
