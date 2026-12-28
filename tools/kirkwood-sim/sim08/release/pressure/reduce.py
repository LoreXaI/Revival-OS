"""Reconcile pre-yield MD events and scheduler ticks. Private names never leave the guest."""

from collections import Counter
from itertools import pairwise, product
from pathlib import Path
from struct import iter_unpack, pack, unpack
from types import FunctionType

from ... import measure
from ...measure import check
from ..observed import decode

HERE = Path(__file__).parent
KEYS = (
    "phase",
    "site",
    "count",
    "other",
    "need",
    "entered",
    "switched",
    "pending",
    "after_other",
    "sum_ns",
    "max_ns",
    "disagreement",
)


def extract(root):
    out = {}
    for phase, active in product(("early", "late"), ("off", "on", "classes")):
        name = phase + "-" + active

        def split(raw, fine, cap, active=active):
            header = list(unpack("<8I4Q", raw[:64]))
            check(
                len(raw) == 64 * (header[5] + 1)
                and header[5] <= header[4]
                and header[2] == (16 if active == "off" else 80)
            )
            clean = bytearray()
            samples = []
            tasks = []
            prev = header[8]
            for i, (stamp, _, g, e, *v) in enumerate(iter_unpack("<QIHH12I", raw[64:])):
                check(prev <= stamp <= header[10])
                prev = stamp
                if g == 5:
                    clean.extend(raw[(i + 1) * 64 : (i + 2) * 64])
                    continue
                check(active != "off" and g == 7 and e in (16, 17, 18))
                if e == 18:
                    check(active == "classes" and v[0] in (1, 2))
                    t0 = v[9] + (v[10] << 32)
                    check(header[8] <= t0 <= stamp)
                    tasks.append([t0, *v[:9], stamp - t0])
                elif e == 16:
                    (
                        site,
                        count,
                        solo,
                        need,
                        pending,
                        entered,
                        switched,
                        lo,
                        hi,
                        low,
                        high,
                        after,
                    ) = v
                    begin = lo + (hi << 32)
                    span = low + (high << 32)
                    check(site in (1, 2) and count >= 1 and begin + span <= stamp)
                    samples.append(
                        [
                            begin,
                            site,
                            count,
                            solo,
                            need,
                            int(bool(pending)),
                            entered,
                            switched,
                            span,
                            after,
                        ]
                    )
                else:
                    samples.append([stamp, 0, v[1], v[2], v[3], int(bool(v[4]))])
            header[2] = 16
            header[5] = len(clean) // 64
            md, start, done = decode(
                pack("<8I4Q", *header) + clean, fine, cap, original=True
            )
            for k in ("zero", "start_ns", "entry_times_ns"):
                md.pop(k)
            for v in samples:
                v[0] -= start
            if active != "off":
                types = Counter(v[1] for v in samples)
                check(
                    types[1] == 4096 and types[2] == md["events"][6] and types[0] > 1000
                )
            check(
                len(tasks)
                == ((4096 + md["events"][6]) // 61 if active == "classes" else 0)
            )
            md["classes"] = [[t - start, *v] for t, *v in tasks]
            md["scheduler"] = samples
            return md, start, done

        series = FunctionType(
            measure.series.__code__, dict(vars(measure), decode=split, HERE=HERE)
        )
        entry = series(root / name, "classes" if active == "classes" else "pressure")
        check(entry["rows"][0]["lead_ms"] == (5250 if phase == "early" else 5750))
        out[name] = entry
    return out


def summarize(run):
    (r,) = run["rows"]
    md = r["md"]
    lo, hi = md["origin_ns"]
    ticks = r["ticks_total"]
    ends = [0] + [v[2] for v in r["reads_ns"]]
    result = {
        "busy": sum(ticks[:3] + ticks[5:]),
        "get": round(49e9 / r["duration_ns"], 4),
        "gap_ms": max(b - a for a, b in pairwise(ends)) / 1e6,
        "check": round(8191 / 16 * 1e9 / md["duration_ns"], 4),
        "offset_width_ms": (hi - lo) / 1e6,
        "records": len(md["classes"])
        + len(md["scheduler"])
        + sum(md["events"].values()),
    }
    if not md["scheduler"]:
        return result
    groups = []
    tick = {}
    margin = 250000000
    for phase in ("outside", "inside"):

        def select(v, phase=phase):
            start = v[0]
            finish = start + (v[8] if v[1] else 0)
            if start < margin or finish >= md["duration_ns"] - margin:
                return False
            if phase == "outside":
                return finish + hi < -margin or start + lo >= r["duration_ns"] + margin
            return start + lo >= margin and finish + hi < r["duration_ns"] - margin

        cohort = list(filter(select, md["scheduler"]))
        scans = [v for v in md["classes"] if select([v[0], 1, 0, 0, 0, 0, 0, 0, v[-1]])]
        if scans:
            agree = [v for v in scans if v[2] == v[3] == 1 + sum(v[4:10])]
            result[phase + "_ready"] = [
                len(scans),
                len(agree),
                *[sum(v[i] > 0 for v in agree) for i in range(4, 10)],
                sum(bool(v[4]) and sum(v[5:10]) == 0 for v in agree),
                sum(v[-1] for v in scans),
            ]
        for site in [1, 2]:
            a = [v for v in cohort if v[1] == site]
            check(bool(a))
            result.setdefault("runnable", {})[phase + str(site)] = dict(
                Counter(str(v[2]) for v in a)
            )
            groups.append(
                [
                    phase,
                    site,
                    len(a),
                    sum(not v[3] for v in a),
                    sum(v[4] for v in a),
                    sum(v[6] for v in a),
                    sum(v[7] > 0 for v in a),
                    sum(v[5] for v in a),
                    sum(v[9] > 1 for v in a),
                    sum(v[8] for v in a),
                    max(v[8] for v in a),
                    sum((v[2] == 1) != bool(v[3]) for v in a),
                ]
            )
        t = [v for v in cohort if not v[1]]
        tick[phase] = [
            len(t),
            sum(v[2] > 1 for v in t),
            sum(v[5] for v in t),
            *[sum(v[3] == k for v in t) for k in range(7)],
        ]
    result.update(by_site=groups, by_tick=tick)
    # Retrospective only. Use the same first 50 ms for every gap; do not
    # condition the length of the observation on the subsequent pause.
    prefix = []
    for a, b in pairwise(ends):
        if b - a <= 50000000:
            continue
        samples = [
            v
            for v in md["scheduler"]
            if v[1] and a <= v[0] + lo and v[0] + hi < a + 50000000
        ]
        possible = sum(
            bool(v[1]) and a <= v[0] + hi and v[0] + lo < a + 50000000
            for v in md["scheduler"]
        )
        prefix.append([b - a, len(samples), sum(not v[3] for v in samples), possible])
    result["prefix"] = prefix
    return result


def report(inputs):
    return {
        "columns": KEYS,
        "ready_columns": [
            "all",
            "consistent",
            "raid1d",
            "other_md",
            "smbd",
            "worker",
            "kernel",
            "other",
            "raid1d_only",
            "sum_scan_ns",
        ],
        "tick_columns": [
            "total",
            "multi",
            "pending",
            "idle",
            "smbd",
            "md",
            "worker",
            "ksoftirqd",
            "other_kernel",
            "other",
        ],
        "runs": {k: summarize(v) for k, v in inputs.items()},
    }
