# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare equal useful volumes. An incomplete block never becomes an ABBA verdict."""

from itertools import combinations_with_replacement

from sim07 import network, score
from sim07c import progress

from . import check, source


def candidates(item):
    t = item["tcp"]
    vectors = [size for body in item["bodies"] for size in (4, 52, body)]
    n = t["total_retrans"]
    b = t["bytes_retrans"]
    check(
        0 <= n <= 7 and sum(vectors) == t["bytes_acked"] == t["bytes_sent"] - b,
        "request bytes",
    )
    geometry = len(vectors) == t["data_segs_out"] - n
    choices = (
        [
            list(c)
            for c in combinations_with_replacement(sorted(set(vectors)), n)
            if sum(c) == b
        ]
        if geometry and n
        else []
    )
    if "visible" in item:
        check(
            item["visible"]["sizes"] == vectors
            and len(item["visible"]["repeats"]) == n
            and sum(item["visible"]["repeats"]) == b,
            "visible client geometry",
        )
    return {
        "vectors_match": geometry,
        "segments": n,
        "repeated_B": b,
        "solutions": choices,
        "observed": item.get("visible", {}).get("repeats"),
    }


def reverse(a, rows):
    verdicts = {}
    for name, r in rows.items():
        item = a["client"][name]
        t = item["tcp"]
        check(
            item["phases"]
            == {
                "before": [140, 105],
                "during": [113] * (7 if name == "a8" else 49),
                "after": [88],
            },
            "request phase",
        )
        check(
            r["tcp"]["nas"]["total_retrans"] == 0
            and all(t[k] == v for k, v in r["tcp"]["pc"].items() if k in t)
            and item["bodies"]
            == [140, 105] + [113] * (7 if name == "a8" else 49) + [88],
            "PC sample",
        )
        verdicts[name] = dict(
            **candidates(item), dsack=t["dsack_dups"], rto=t["total_rto"]
        )
    checks = {k: candidates(v) for k, v in sorted(a["controls"].items())}
    return {
        "rows": verdicts,
        "visible94": candidates(a["client"]["94"]),
        "compatible": sum(v["vectors_match"] for v in checks.values()),
        "unique_positive": sum(len(v["solutions"]) == 1 for v in checks.values()),
        "rejected": [k for k, v in checks.items() if not v["vectors_match"]],
    }


def stages(r):
    p = r["proxy"]
    totals = {
        "before_submit": sum(r["submit_ns"]) - sum(r["delivery_ns"][:-1]),
        "to_header": sum(p["submit_to_header_ns"]),
        "drain": sum(p["header_to_drain_ns"]),
        "to_recv": sum(p["drain_to_recv_ns"]),
        "to_sink": sum(r["delivery_ns"]) - sum(r["recv_ns"]),
        "end": r["app_ns"] - r["delivery_ns"][-1],
    }
    check(
        min(totals.values()) >= 0 and sum(totals.values()) == r["app_ns"], "accounting"
    )
    return totals


def single(r, frozen):
    c = r["cap_B"] // network.MIB
    ts = r["delivery_ns"]
    profile = frozen["predictions"][str(c)]
    limits = frozen["rules"]
    left, right = ts[32 // c - 1] - ts[16 // c - 1], ts[48 // c - 1] - ts[32 // c - 1]
    errors = [
        score.relative(pred * 1000, obs)
        for pred, obs in zip(profile["intervals_us"], (left, right), strict=True)
    ]
    drift = profile["delta_us"] * 1000 - (right - left)
    duration = score.relative(profile["duration_us"] * 1000, r["app_ns"])
    return {
        "duration_error": duration,
        "interval_errors": errors,
        "drift_error_ns": drift,
        "duration_ok": abs(duration) <= limits["max_relative_duration_error"],
        "intervals_ok": all(
            abs(x) <= limits["max_relative_interval_error"] for x in errors
        ),
        "drift_ok": abs(drift) <= limits["equal_volume_delta_error_us"] * 1000,
        "max_gap_error": score.relative(profile["max_gap_us"] * 1000, r["max_gap_ns"]),
        "worker_model_ms": 49 * network.PROFILE[f"smb{c}"][1] / 1000,
        "worker_ms": r["worker"]["worker_ms"],
        "stages_ns": stages(r),
    }


def compare(a):
    s = source("smb")
    check(
        s["paired"] is None
        and s["stop"]["slot"] == "a2"
        and [r["slot"] for r in s["rows"]] == ["a8", "b1", "b2"],
        "guard",
    )
    frozen = score.frozen("smb")
    eight, one, _ = [progress.physical("phy01", r) for r in s["rows"]]
    pair = progress.compare(one, eight)
    rows = {r["slot"]: r for r in s["rows"]}
    result = {k: single(r, frozen) for k, r in rows.items()}
    delta = {
        k: result["b1"]["stages_ns"][k] - v
        for k, v in result["a8"]["stages_ns"].items()
    }
    check(sum(delta.values()) == pair["get_delta_ns"], "gap delta")
    predicted = (
        frozen["predictions"]["1"]["duration_us"]
        - frozen["predictions"]["8"]["duration_us"]
    ) * 1000
    ratio = rows["a8"]["app_ns"] / rows["b1"]["app_ns"]
    return {
        "rate_ratio": ratio,
        "sim07_rate_pass": ratio >= frozen["rules"]["min_rate_ratio_1_over_8"],
        "phy01_rate_pass": source("closure")["descriptive_first_pair"]["rate_pass"],
        "balanced": None,
        "rows": result,
        "first_pair": pair,
        "stage_delta_ns": delta,
        "duration_delta_model_ns": predicted,
        "duration_delta_error_ns": predicted - pair["get_delta_ns"],
        "client": reverse(a, rows | {r["arm"]: r for r in source("igb")["rows"]}),
    }


def isolated(cap, worker_us=0, wait_us=0):
    """Reuse SIM-07 service stages. Perturb one fixed demand per READ on the same core."""
    from dataclasses import replace

    from sim07 import model

    check(cap in (1, 8) and min(worker_us, wait_us) >= 0, "isolated case")
    c = model.Case("smb" + str(cap))
    engine = model.Engine(c.quantum_us)
    sinks = []

    def background():
        engine.launch("system", iter([("task", model.IDLE[c.idle])]), lambda: None)
        engine.later(100000, "system", background)

    def requests():
        for offset in range(0, c.mib, cap):
            size = min(cap, c.mib - offset) * network.MIB
            net = model.COST(c.primary, size, "GE0", variant=c.variant, ack_every=None)
            net = replace(
                net, worker_us=net.worker_us + worker_us, wait_us=net.wait_us + wait_us
            )
            yield from model.stages(c, net, model.DISK("ram")["read"], size, 0, 0)
            sinks.append(engine.now)

    engine.later(0, "system", background)
    engine.launch("primary", requests(), engine.stop)
    engine.run()
    return {
        "duration_us": sinks[-1],
        "first_us": sinks[0],
        "max_gap_us": max(y - x for x, y in zip([0] + sinks[:-1], sinks, strict=True)),
        "worker_us": engine.cpu_done["primary", "task"],
    }


def sensitivity():
    frozen = score.frozen("smb")
    result = []
    for worker, wait in (
        [(0, 0)]
        + [(x, 0) for x in (1000, 2000, 4000, 8000)]
        + [(0, x) for x in (1000, 2000, 4000, 8000)]
    ):
        one, eight = [isolated(cap, worker, wait) for cap in (1, 8)]
        if not worker + wait:
            for cap, r in zip(("1", "8"), (one, eight), strict=True):
                check(
                    all(
                        r[k] == frozen["predictions"][cap][k]
                        for k in ("duration_us", "max_gap_us", "first_us")
                    ),
                    "service regression",
                )
        result.append(
            {
                "worker_us_per_read": worker,
                "wait_us_per_read": wait,
                "one": one,
                "eight": eight,
                "duration_delta_us": one["duration_us"] - eight["duration_us"],
                "worker_delta_us": one["worker_us"] - eight["worker_us"],
                "rate_ratio": eight["duration_us"] / one["duration_us"],
            }
        )
    return result
