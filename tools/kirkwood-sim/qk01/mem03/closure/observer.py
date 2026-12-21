# SPDX-License-Identifier: GPL-3.0-or-later
"""Open-loop observer demand on one core. No per-process attribution or retiming."""
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path

from . import accounting, stock
from .stock import require

DATA = Path(__file__).resolve().parents[5] / "wiki/docs/testing/evidence/mem03-close/v1"
PINS = {
    "aa.json": "169ad361a3b6ef87d7b3bf4cd0c277e89bc53684018ba4319c89894ba6fd1681",
    "exposure.json": "ad6d37f9913c88ae86e5c147b1ae4f357ed7bf2a9b66382d5637f2d573e17d2f",
    "protocol-v1.json": "850d4e5a7acb6280ba36b54f58e9aa7f6cf4446086853ac3ce282afbdb805c97",
}
# Independent stress points, not estimates. The last case charges equal work
# per full request, unlike the shares that grow with response time.
CASES = {
    "zero": {},
    "dashboard_only": {"dashboard_pct": 10},
    "health_only": {"health_pct": 10},
    "joint": {"dashboard_pct": 10, "health_pct": 10},
    "stress": {"dashboard_pct": 25, "health_pct": 25},
    "fixed": {"ns_per_request": 50_000_000},
}


def load(name):
    raw = (DATA / name).read_bytes()
    require(sha256(raw).hexdigest() == PINS[name], name + " drift")
    return json.loads(raw)


def slices(spans, start, end):
    """Disjoint [lo, hi) intervals, carrying the original full RPC durations.

    Times are host-relative nanoseconds. Zero duration means inactive. Preserve
    full durations even for calls crossing a GET or sink boundary.
    """
    require(0 <= start < end, "empty window")
    edges = {start, end}
    for owner in ("dashboard", "health"):
        prev = None
        for a, b in spans[owner]:
            require(type(a) is int and type(b) is int and a < b, "invalid interval")
            require(prev is None or prev <= a, "concurrent calls on serial channel")
            prev = b
            edges.update(t for t in (a, b) if start < t < end)
    cuts = sorted(edges)
    for lo, hi in zip(cuts, cuts[1:]):
        lengths = [next((b-a for a, b in spans[k] if a <= lo < b), 0)
                   for k in ("dashboard", "health")]
        yield lo, hi, *lengths


def demand(parts, dashboard_pct=0, health_pct=0, ns_per_request=0):
    """Integrate hypothetical CPU service, not an additional measured cost."""
    require(all(type(x) is int and x >= 0 for x in (dashboard_pct, health_pct, ns_per_request))
            and dashboard_pct + health_pct <= 100, "invalid one-core shares")
    require(not ns_per_request or not (dashboard_pct or health_pct), "mixed cost models")
    total = 0
    for lo, hi, d, h in parts:
        if ns_per_request:
            share = sum(Fraction(ns_per_request, n) for n in (d, h) if n)
            require(share <= 1, "fixed cost infeasible on one core")
        else:
            share = Fraction((dashboard_pct if d else 0) + (health_pct if h else 0), 100)
        total += (hi-lo)*share
    return round(total)


def window(spans, start, end):
    parts = list(slices(spans, start, end))
    durations = [0]*4
    for lo, hi, d, h in parts:
        durations[bool(d) + 2*bool(h)] += hi-lo
    require(sum(durations) == end-start, "wall balance")
    neither, dashboard, health, both = durations
    return dict(duration_ns=end-start, neither_ns=neither, dashboard_only_ns=dashboard,
                health_only_ns=health, both_ns=both,
                hypothetical_cpu_ns={k: demand(parts, **v) for k, v in CASES.items()})


def project(row, spans, acc):
    end = row["elapsed_ns"]
    require([b-a for a, b in spans["dashboard"] if 0 <= a < end] == row["dashboard_ns"],
            "dashboard mismatch")
    fourth, fifth = row["sink"][3:5]
    get = window(spans, 0, end)
    gap = window(spans, fourth, fifth)
    for owner in ("dashboard", "health"):
        require(get[owner+"_only_ns"]+get["both_ns"] == acc[owner+"_overlap_ns"]
                and gap[owner+"_only_ns"]+gap["both_ns"] == acc[owner+"_4_5_ns"],
                "exposure balance")
    return dict(id=row["id"], get=get, gap_4_5=gap,
                read_5_6_start_from_sink_4_ns=[frame[1]-fourth for frame in row["frames"][4:6]],
                observed_ticks={k: acc[k] for k in ("busy", "worker", "other_busy_est",
                                                     "system", "worker_system", "other_system_est")},
                retrans=acc["retrans"])


def pair(first, second):
    def difference(left, right):
        return {key: right[key]-value for key, value in left.items()}

    get = second["get"]["duration_ns"]-first["get"]["duration_ns"]
    gap = second["gap_4_5"]["duration_ns"]-first["gap_4_5"]["duration_ns"]
    return dict(ids=[first["id"], second["id"]], get_ns=get, gap_4_5_ns=gap,
                gap_fraction_of_get_delta=gap/get if get else None,
                retrans=[first["retrans"], second["retrans"]],
                observed_ticks=difference(first["observed_ticks"], second["observed_ticks"]),
                hypothetical_cpu_ns={k: difference(first[k]["hypothetical_cpu_ns"],
                                                    second[k]["hypothetical_cpu_ns"])
                                     for k in ("get", "gap_4_5")})


def report():
    rows, spans = load("aa.json"), load("exposure.json")
    control = stock.report(rows, load("protocol-v1.json")["AA"])
    accounts = accounting.report(rows, spans)
    values = [project(r, s, a) for r, s, a in zip(rows, spans, accounts["values"], strict=True)]
    return dict(schema="mem03-observer-v1", source_sha256=PINS,
                profile="H3/r5 S1 stock, 49 MiB GET, isolated, probes off",
                source_kind="physical intervals, simulated demand", causal=False,
                fit_allowed=False, decision_eligible=False, provider=None,
                observed_cpu_ns={"dashboard": None, "health": None, "irq_watcher": None},
                observed_gap_cpu_ns=None, ticks_per_second=100, cases=CASES,
                assumptions=["Fixed client timeline, no feedback, no clock subtraction across hosts.",
                             "Uniform one-core service within each in-flight RPC, including clipped requests.",
                             "IRQ watcher excluded from this sensitivity. Its latency is not IRQ time.",
                             "Observed residuals include endpoint skew. Never add simulated cost to them."],
                noisy=control["noisy"], windows=values,
                second_minus_first=[pair(a, b) for a, b in zip(values[::2], values[1::2])])


if __name__ == "__main__":
    print(json.dumps(report(), indent=2, sort_keys=True, allow_nan=False))
