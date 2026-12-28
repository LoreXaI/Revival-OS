# SPDX-License-Identifier: GPL-3.0-or-later
"""Three QK-TCP series. All byte counts are synthetic, clocks are per endpoint."""

import json
from hashlib import sha256
from statistics import median

from . import lowat, nonblock, transfer
from .transfer import HERE, check, digest

RUNS = {
    "transport": (transfer, "PLAN.md"),
    "lowat": (lowat, "CREDIT.md"),
    "nonblock": (nonblock, "ASYNC.md"),
}
BASE = ("pread64", "native", "native")


def extract(root):
    data = {}
    for name, (mod, note) in RUNS.items():
        p = root / name
        pins = json.loads((p / "sources.json").read_bytes())
        check(
            pins["plan"] == digest(HERE / note)
            and pins["eth06/qk_tcp/endpoint.c"]
            == sha256(mod.instrument().encode()).hexdigest(),
            "instrument",
        )
        src = p / "guest.jsonl"
        rows = []
        for line in src.read_bytes().splitlines():
            raw = json.loads(line)
            # Strip individual TCP sequence information. Keep aggregated clocks.
            del raw["trace"]["overlap_sample"]
            rows.append(raw)
        data[name] = {"origin": digest(src), "sources": pins, "rows": rows}
    return data


def series(r, prefix):
    return [r[f"{prefix}{i}"] for i in range(64)]


def summarize(name, d):
    t, r = d["results"]
    cfg = d["case"]
    mode = cfg["pause_ms"]
    trace = d["trace"]
    check(
        trace["unique_B"] == 4194304
        and t["mss_start"] == t["mss_end"] == cfg.get("mss", 1448)
        and not d["link"]["dropped_frames"],
        "dose",
    )
    check(
        sum(int(k) * v for k, v in trace["payload_hist"].items())
        == 4194304 + t["retrans_B"],
        "TCP",
    )

    def endpoint(p):
        marks = series(p, "d")
        check(
            0 < p["first_return"] <= marks[0]
            and marks == sorted(marks)
            and marks[-1] <= p["elapsed_ns"] <= p["drain"],
            "order",
        )
        return sum(p[k] for k in ("user", "nice", "system", "irq", "softirq")) * 10

    tc, rc = map(endpoint, (t, r))
    marks = series(r, "d")
    gaps = [j - i for i, j in zip([0] + marks[:-1], marks, strict=True)]
    clean = not any(
        p[k]
        for p in (t, r)
        for k in ("rx_dropped", "rx_errors", "rx_missed", "rx_fifo")
    )
    row = {
        "rotation": cfg["rotation"],
        "clean": clean,
        "retrans": t["retrans"],
        "dsack": t["dsack_dups"],
        "tx_busy_ms": tc,
        "rx_busy_ms": rc,
        "tx_task_ms": t["cpu_ns"] / 1e6,
        "rx_task_ms": r["cpu_ns"] / 1e6,
        "tx_calls": t["syscalls"],
        "rx_calls": r["syscalls"],
        "pread": t["reads"],
        "tx_done_ms": t["elapsed_ns"] / 1e6,
        "drain_ms": t["drain"] / 1e6,
        "rx_ms": r["elapsed_ns"] / 1e6,
        "MiB_s": 4e9 / r["elapsed_ns"],
        "first_ms": r["first_return"] / 1e6,
        "block_ms": marks[0] / 1e6,
        "p95_ms": sorted(gaps)[60] / 1e6,
        "max_ms": max(gaps) / 1e6,
    }
    if name == "reuse":
        return row
    if name in ("producer", "boundary"):
        row.update(
            max_charge=max(series(t, "charge")),
            max_nsd=max(series(t, "nsd")),
            waits=t["waits"],
            partial=t["partial"],
            probes=t["global_loss_probes"],
            attempts=t["syscalls"] + t["waits"],
            after=t["after"],
            later=t["later"],
        )
    elif name == "transport":
        row.update(
            arm=["pread4", "pread64", "sendfile", "waitall"][mode],
            profile=str(cfg["rate"]),
        )
        check(t["reads"] == (0 if mode == 2 else t["syscalls"]), "read count")
    else:
        check(t["lowat"] == lowat.LIMITS[mode % 4], "threshold")
        row.update(
            arm=str(t["lowat"] // 1024) if mode % 4 else "native",
            profile="paused" if mode >= 4 else "ready",
            max_out=max(series(t, "out")),
            max_nsd=max(series(t, "nsd")),
        )
        if name == "nonblock":
            check(t["reads"] == 64 and t["syscalls"] == 64 + t["partial"], "retry")
            row.update(
                max_charge=max(series(t, "charge")),
                waits=t["waits"],
                partial=t["partial"],
                after=t["after"],
                later=t["later"],
            )
    return row


def compare(name, rows, base):
    first, *middle, last = rows
    check(
        first["rotation"] == 0
        and last["rotation"] == 5
        and first["arm"] == last["arm"] == base,
        "controls",
    )
    refs = {r["rotation"]: r for r in middle if r["arm"] == base}

    def delta(k, a, b):
        return abs(a[k] - b[k])

    controls = {
        k: delta(k, first, last)
        <= max(
            20 if k.endswith("busy_ms") else 0,
            first[k] * (0.1 if k.endswith("busy_ms") else 0.05),
        )
        and first["clean"]
        and last["clean"]
        for k in ("rx_ms", "tx_busy_ms", "rx_busy_ms")
    }
    result = {}
    for arm in sorted({r["arm"] for r in middle}):
        pairs = [
            (refs[r["rotation"]], r)
            for r in middle
            if r["arm"] == arm and refs[r["rotation"]]["clean"] and r["clean"]
        ]
        side = "rx" if arm == "waitall" else "tx"
        cpu = side + "_busy_ms"

        def change(k, pairs=pairs):
            return median(100 * (b[k] / a[k] - 1) for a, b in pairs)

        def med(k, pairs=pairs):
            return median(b[k] for a, b in pairs)

        if not pairs:
            result[arm] = {"n": 0}
            continue
        p95_delta = median(b["p95_ms"] - a["p95_ms"] for a, b in pairs)
        latency = p95_delta <= max(1, 0.1 * median(a["p95_ms"] for a, b in pairs))
        verdict = {
            "n": len(pairs),
            "median": {
                k: med(k)
                for k in pairs[0][1]
                if k not in ("profile", "arm", "rotation", "clean")
            },
            "change_pct": {
                k: change(k)
                for k in ("rx_ms", "MiB_s", "drain_ms", "tx_task_ms", "rx_task_ms")
            },
            "p95_delta_ms": p95_delta,
            "latency": latency,
        }
        if name in ("transport", "producer", "boundary", "reuse", "budget"):
            wins = sum(b["MiB_s"] > a["MiB_s"] and b[cpu] < a[cpu] for a, b in pairs)
            verdict.update(
                wins=wins,
                service_pass=controls["rx_ms"]
                and controls[cpu]
                and wins >= 3
                and latency
                and change("MiB_s") >= 5
                and all(a[cpu] for a, b in pairs)
                and change(cpu) <= -5,
            )
        else:
            metric, limit = (
                ("max_charge", 0.75) if name == "nonblock" else ("max_nsd", 0.5)
            )
            wins = sum(b[metric] <= limit * a[metric] for a, b in pairs)
            verdict.update(
                wins=wins,
                queue_pass=controls["rx_ms"]
                and wins >= 3
                and latency
                and change("rx_ms") <= 5
                and (name == "lowat" or change("drain_ms") <= 5),
                queue_pct=change(metric),
            )
        if name in ("producer", "boundary", "reuse", "budget"):
            verdict["tx_task_wins"] = sum(
                b["tx_task_ms"] < a["tx_task_ms"] for a, b in pairs
            )
            if all(a["tx_busy_ms"] for a, b in pairs):
                verdict["change_pct"]["tx_busy_ms"] = change("tx_busy_ms")
            if name == "reuse":
                verdict["change_pct"]["finish_ms"] = change("finish_ms")
                verdict["progress_delta"] = median(
                    b["progress"] - a["progress"] for a, b in pairs
                )
                verdict["service_pass"] &= (
                    verdict["progress_delta"] >= -1 and change("finish_ms") <= 0
                )
        result[arm] = verdict
    return {"controls": controls, "arms": result}


def report(data):
    result = {}
    for base, (name, (mod, note)) in zip(BASE, RUNS.items(), strict=True):
        group = data[name]
        check(
            group["sources"]["plan"] == digest(HERE / note)
            and group["sources"]["eth06/qk_tcp/endpoint.c"]
            == sha256(mod.instrument().encode()).hexdigest(),
            "lineage",
        )
        check(mod.plan() == [d["case"] for d in group["rows"]], "plan")
        rows = [summarize(name, d) for d in group["rows"]]
        result[name] = {
            "rows": rows,
            "clean": sum(r["clean"] for r in rows),
            "profiles": {
                pr: compare(name, [r for r in rows if r["profile"] == pr], base)
                for pr in sorted({r["profile"] for r in rows})
            },
        }
    return result
