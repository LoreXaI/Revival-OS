# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent of QEMU. Keep all runs and compare neighbours only."""

from hashlib import sha256
from itertools import pairwise
from math import ceil
from statistics import median

from mem04 import admission, budget
from mem04.transfer import check, digest

from . import copy, gate, interactive


def extract(root):
    return budget.extract(
        root, ("gate", "edge", "copy", "mirror", "confirm", "interactive", "relax")
    )


def audit(data, plan, source, protocol):
    inputs = data["sources"]
    check(
        inputs["plan"] == digest(gate.HERE / protocol)
        and inputs["eth06/qk_tcp/endpoint.c"] == sha256(source.encode()).hexdigest(),
        "inputs",
    )
    import json

    from mem04.transfer import QK

    pins = json.loads((QK / "inputs.json").read_bytes())["sha256"]
    check(
        all(
            inputs[k] == pins[k]
            for k in ("kernel", "kconfig", "qemu", "system_arm", "dtc", "dtb")
        )
        and all(
            inputs[k] == digest(QK / "eth06/qk_tcp" / (k + ".py"))
            for k in ("run", "link")
        ),
        "fixture",
    )
    for d, c in zip(data["rows"], plan, strict=True):
        check(d["case"] == c and not d["link"]["dropped_frames"], "case or loss")
        t, r = d["results"]
        check(
            t["final_queued"] == 0
            and t["lowat"] == 0
            and t["mss_start"] == t["mss_end"] == c["mss"]
            and d["trace"]["unique_B"] == 4 * c["size"]
            and t["syscalls"] == 4 + t["partial"],
            "TCP",
        )
        check(
            not any(
                p[k]
                for p in (t, r)
                for k in ("rx_dropped", "rx_errors", "rx_missed", "rx_fifo")
            ),
            "NIC",
        )
        yield d


def predictions(data, edge):
    samples = []
    for d in audit(
        data, gate.plan(edge), gate.source(edge), "EDGE.md" if edge else "PLAN.md"
    ):
        t = d["results"][0]
        c = d["case"]
        m, w, s, length = c["mss"], c["window"], int(c["arm"]), c["size"]
        check(
            t["begin_snd"] == s == t["final_snd"] == t["target"]
            and t["begin_cwnd"] == 10
            and t["begin_window"] == w,
            "initial state",
        )
        if c["peer"] < 0:
            continue
        fixed = admission.predict(m, w, length, s)
        samples.append(
            {
                "peer": c["peer"],
                "j": c["step"],
                "delay": c["delay_us"],
                "delta": c["delta"],
                "size": length,
                "observed": t["firstbytes"],
                "advanced": t["advanced"],
                "charge": t["charged"],
                "static": fixed,
                "free": length if not c["delay_us"] else fixed,
                "first": gate.predict(c, False),
                "alloc": gate.predict(c, True),
            }
        )

    def score(rows):
        return dict(
            n=len(rows),
            **{
                k: sum(r[k] == r["observed"] for r in rows)
                for k in ("static", "free", "first", "alloc")
            },
            partial_with_ack=sum(
                r["advanced"] > 0 and r["observed"] < r["size"] for r in rows
            ),
        )

    return {
        "all": score(samples),
        "long": score([r for r in samples if r["size"] == 1048712]),
        "early": score([r for r in samples if r["j"] <= 16]),
        "holdout": score([r for r in samples if edge or r["peer"] >= 3]),
        "by_delay": {
            str(x): score([r for r in samples if r["delay"] == x])
            for x in sorted({r["delay"] for r in samples})
        },
        "rows": samples,
    }


def p95(values):
    return sorted(values)[ceil(len(values) * 0.95) - 1]


def measure(d, http, period=10):
    base = budget.row(d, True)
    t, r = d["results"]
    check(t["finish"] >= t["drain"] > 250000000, "overlap")
    base.update(finish_ms=t["finish"] / 1e6)
    if not http:
        marks = [t[f"u{i}"] for i in range(copy.units())]
        check(
            0 < t["started"] <= marks[0]
            and sorted(marks) == marks
            and t["finish"] >= marks[-1] > 250000000,
            "completion",
        )
        dt = [(b - a) / 1e6 for a, b in pairwise([0] + marks)]
        base.update(
            copy_cpu_ms=t["copy_cpu"] / 1e6,
            copy_ms=marks[-1] / 1e6,
            start_ms=t["started"] / 1e6,
            other_ms=p95(dt),
            worst_ms=max(dt),
            **{
                f"blocks{x}": sum(a <= x * 1000000 for a in marks)
                for x in (150, 250, 350)
            },
        )
    else:
        count = 240 // period
        sent = [r[f"sent{i}"] for i in range(count)]
        done = [r[f"done{i}"] for i in range(count)]
        due = [(i + 1) * period * 1000000 for i in range(count)]
        check(
            all(
                max(d, earlier) <= a <= b
                for d, earlier, a, b in zip(due, [0] + done, sent, done)
            ),
            "timer order",
        )
        a, b = d["trace"]["http"]["directions"]
        check(
            a["unique_B"]
            == count
            * (
                1024
                + len(
                    "HTTP/1.1 200 OK\r\nContent-Type: application/octet-stream\r\nContent-Length: 1024\r\n\r\n"
                )
            )
            and b["unique_B"]
            == count * len("GET /status HTTP/1.1\r\nHost: fixture.invalid\r\n\r\n"),
            "HTTP volume",
        )
        gaps = [(b - a) / 1e6 for a, b in zip(due, done)]
        base.update(
            other_ms=p95(gaps),
            worst_ms=max(gaps),
            backlog=sum(a - d >= period * 1000000 for a, d in zip(sent, due)),
            on_time=sum(dt <= period for dt in gaps),
            wait_ms=p95([(b - a) / 1e6 for a, b in zip(due, sent)]),
            network_ms=p95([(b - a) / 1e6 for a, b in zip(sent, done)]),
            overlap=done[-1] + r["first_return"] <= r["elapsed_ns"],
        )
    return base


def compare(rows, http):
    a0, a1 = rows[0], rows[-1]
    check(
        a0["arm"] == a1["arm"] == "auto" and len({d["profile"] for d in rows}) == 1,
        "controls",
    )
    pairs = [
        sorted(rows[i : i + 2], key=lambda d: d["arm"] != "auto")
        for i in range(1, len(rows) - 1, 2)
    ]
    check(all(a["arm"] == "auto" and b["arm"] == "2048" for a, b in pairs), "pairs")
    fields = [
        "MiB_s",
        "tx_task_ms",
        "tx_busy_ms",
        "p95_ms",
        "drain_ms",
        "finish_ms",
        "attempts",
        "polls",
        "other_ms",
        "worst_ms",
    ]
    fields += (
        ["on_time", "wait_ms", "network_ms"]
        if http
        else ["copy_ms", "copy_cpu_ms", "blocks150", "blocks250", "blocks350"]
    )
    change = {
        k: median(100 * (b[k] / a[k] - 1) for a, b in pairs)
        for k in fields
        if all(a[k] for a, b in pairs)
    }
    delta = {k: median(b[k] - a[k] for a, b in pairs) for k in fields}
    controls = {"time": abs(a1["rx_ms"] / a0["rx_ms"] - 1) <= 0.05}
    if http:
        controls.update(
            latency=abs(a1["other_ms"] - a0["other_ms"])
            <= max(1, 0.1 * a0["other_ms"]),
            coverage=all(x["overlap"] for x in rows),
        )
        wins = sum(
            b["MiB_s"] >= 0.98 * a["MiB_s"] and b["other_ms"] < a["other_ms"]
            for a, b in pairs
        )
        effect = (
            change["other_ms"] <= -10
            and delta["other_ms"] <= -1
            and delta["on_time"] >= 0
        )
    else:
        controls.update(
            progress=abs(a1["blocks250"] / a0["blocks250"] - 1) <= 0.05,
            cpu=abs(a1["tx_busy_ms"] - a0["tx_busy_ms"])
            <= max(20, 0.1 * a0["tx_busy_ms"]),
        )
        wins = sum(
            b["MiB_s"] >= 0.98 * a["MiB_s"] and b["blocks250"] > a["blocks250"]
            for a, b in pairs
        )
        effect = (
            change["blocks250"] >= 5
            and change["finish_ms"] <= 2
            and change["copy_ms"] < 0
            and all(
                delta[k] <= max(1, 0.1 * median(a[k] for a, b in pairs))
                for k in ("p95_ms", "other_ms")
            )
        )
    gross = median(
        100 * (a["tx_task_ms"] - b["tx_task_ms"]) / a["finish_ms"] for a, b in pairs
    )
    return {
        "gross_pct": gross,
        "profile": a0["profile"],
        "controls": controls,
        "wins": wins,
        "pairs": len(pairs),
        "change_pct": change,
        "delta": delta,
        "passed": all(controls.values())
        and effect
        and change["MiB_s"] >= -2
        and wins >= 0.75 * len(pairs),
        "rows": rows,
    }


def service(data, name):
    if name == "relax":
        rows = [
            measure(d, True, 20)
            for d in audit(
                data, interactive.relax_plan(), interactive.relax_source(), "RELAX.md"
            )
        ]
        return [
            compare(rows[i + 1 : i + 11], True) | {"warmup": rows[i]} for i in (0, 11)
        ]
    http = name == "interactive"
    fn = {"confirm": copy.confirm_plan, "mirror": copy.mirror_plan}.get(name, copy.plan)
    src = (
        interactive.source
        if http
        else copy.source
        if name == "copy"
        else copy.mirror_source
    )
    rows = [measure(d, http) for d in audit(data, fn(), src(), name.upper() + ".md")]
    n = len(rows) // 2
    return [compare(rows[:n], http), compare(rows[n:], http)]


def report(data):
    return {
        name: predictions(item, name == "edge")
        if name in ("gate", "edge")
        else service(item, name)
        for name, item in data.items()
    }
