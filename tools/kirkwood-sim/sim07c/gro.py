# SPDX-License-Identifier: GPL-3.0-or-later
"""G12. Pre-GRO delivery clock in the sealed 94 ON capture."""

import json
from itertools import accumulate, pairwise
from math import exp, log
from statistics import median

from sim07.network import MIB, MSS, ROOT
from sim07b.retrans import digest

from .bridge import check
from .progress import read
from .tso import hist

PLAN = "9e7f2ade81f2376382ef84679f800791057a4fce0e1ce010539a2e15326508c2"
FRAME = (MSS + 90) * 8
SIZE = MIB + 136
WINDOWS = (
    1000,
    2000,
    4000,
    8000,
    10000,
    FRAME,
    16000,
    20000,
    32000,
    50000,
    64000,
    80000,
    100000,
    120000,
    150000,
    160000,
    181837,
    15 * FRAME,
    16 * FRAME,
    200000,
    256000,
    512000,
)
SOURCE = "eth06/physical-94-v1/igb.json"


def extract(archive):
    """archive is the directory lab-results. Only the private replay needs PYTHONPATH=qk01."""
    from eth06.peer92.decode import decode
    from eth06.peer92.replay import flow

    src = read(SOURCE)
    base = archive / "eth-06/b/f6-p4-peer-diagnostic/eth06-f6-92-p4-igb-01"
    raw = (base / "capture.bin").read_bytes()
    manifest = (base / "manifest.json").read_bytes()
    sensor = (base / "on-observer.json").read_bytes()
    check(
        digest(raw) == src["capture_sha256"]
        and digest(manifest) == src["block_sha256"]
        and digest(sensor) == json.loads(manifest)["on-observer.json"],
        "94 capture",
    )
    meta = json.loads(sensor)["capture"]
    check(
        meta["ready"]["hooks"] == ["napi_gro_receive_entry", "net_dev_start_xmit"],
        "hook",
    )
    packets, timers = decode(raw, meta, meta["stopped"]["client_port"])
    _, server = flow(packets, block=None)
    rx = [e for e in server["events"] if e["payload_B"]]
    obs = src["observer"]
    check(
        not timers
        and not server["open_gap"]
        and not server["repeated_B"]
        and len(rx) == obs["data_events"],
        "RX",
    )
    rows = []
    for r in obs["delivery"]:
        lo, hi = r["range_B"]
        parts = [e for e in rx if lo <= e["seq"] < hi]
        check(sum(e["payload_B"] for e in parts) == hi - lo == SIZE, "shape")
        changes = []
        prev = lo
        for i, e in enumerate(parts):
            if e["seq"] != prev or e["payload_B"] != MSS:
                changes.append([i, e["seq"] - lo, e["payload_B"]])
            prev = e["end"]
        rows.append(
            {"dt": [v["ns"] - u["ns"] for u, v in pairwise(parts)], "changes": changes}
        )
    return {"capture": digest(raw), "observer": digest(sensor), "reads": rows}


def peak(ts, w):
    left = top = 0
    for i, t in enumerate(ts):
        while t - ts[left] > w:
            left += 1
        top = max(top, i + 1 - left)
    return top


def cluster(dt, threshold):
    starts = [0] + [i + 1 for i, g in enumerate(dt) if g > threshold] + [len(dt) + 1]
    return list(pairwise(starts))


def split(values):
    x = [log(v) for v in values]
    mid = (min(x) + max(x)) / 2
    for _ in range(100):
        a = [v for v in x if v <= mid]
        b = [v for v in x if v > mid]
        check(a and b, "two scales")
        nxt = (sum(a) / len(a) + sum(b) / len(b)) / 2
        if mid == nxt:
            return round(exp(mid))
        mid = nxt
    raise ValueError("gap clustering")


def acf(dt):
    center = sum(dt) / len(dt)
    x = [v - center for v in dt]
    energy = sum(v * v for v in x)
    check(energy > 0, "flat series")
    return [
        round(sum(x[i] * x[i - lag] for i in range(lag, len(dt))) / energy, 6)
        for lag in range(1, 81)
    ]


def decode_row(row, ref):
    dt = row["dt"]
    ts = list(accumulate(dt, initial=0))
    check(
        all(type(x) is int and x > 0 for x in dt)
        and ts[-1] == ref["first_to_last_ns"]
        and max(dt) == ref["longest_silence_ns"],
        "clock",
    )
    diff = {i: (a, n) for i, a, n in row["changes"]}
    check(
        len(diff) == len(row["changes"]) and all(0 <= i < len(ts) for i in diff),
        "change index",
    )
    pos = 0
    spans = []
    for i in range(len(ts)):
        lo, size = diff.get(i, (pos, MSS))
        check(0 < size <= MSS, "length")
        pos = lo + size
        spans.append((lo, pos))
    edge = 0
    for lo, hi in sorted(spans):
        check(lo == edge, "coverage")
        edge = hi
    check(edge == SIZE, "dose")
    return ts, spans


def summary(rows, threshold, detail=False):
    sizes = []
    periods = []
    idle = []
    active = []
    for ts, dt in rows:
        groups = cluster(dt, threshold)
        for i, j in groups[1:-1]:
            sizes.append(j - i)
            periods.append(ts[j] - ts[i])
            idle.append(dt[j - 1])
            active.append(ts[j - 1] - ts[i])
    extra = {}
    if detail:
        extra["near_2us"] = {
            str(v): sum(abs(t - v) <= 2000 for t in periods)
            for v in (15 * FRAME, 192000, 16 * FRAME)
        }
        extra["by_size_ns"] = {
            str(n): [
                median(v for k, v in zip(sizes, x, strict=True) if k == n)
                for x in (periods, idle, active)
            ]
            for n in (14, 15, 16)
            if n in sizes
        }
    return {
        **extra,
        "size": hist(sizes),
        "n": len(sizes),
        "over16": sum(x > 16 for x in sizes),
        "start_step_median_ns": median(periods),
        "last_gap_median_ns": median(idle),
        "span_median_ns": median(active),
    }


def gaps(spans, ts, groups):
    loc = {i: [a + 1, b - a, i - a + 1] for a, b in groups for i in range(a, b)}
    edge = 0
    out = []
    for i, (lo, hi) in enumerate(spans):
        if lo > edge:
            fills = [j for j, (a, b) in enumerate(spans) if edge <= a < b <= lo]
            out.append(
                {
                    "offset": edge,
                    "size_B": lo - edge,
                    "reveal_index": i + 1,
                    "before_ns": ts[i] - ts[i - 1],
                    "reveal_group": loc[i],
                    "first_fill_group": loc[fills[0]],
                    "last_fill_group": loc[fills[-1]],
                    "first_fill_ns": ts[fills[0]] - ts[i],
                    "complete_ns": ts[fills[-1]] - ts[i],
                }
            )
        edge = max(edge, hi)
    return out


def report(data):
    src = read(SOURCE)
    w = (ROOT.parent / "sim07/v2/witness.json").read_bytes()
    check(
        digest(w) == "754bc197ed3c4f38fd7c807f1fb584b56eca8873f9413af00d55f247c411461a",
        "prefix",
    )
    original = json.loads(w)
    check(
        data["capture"] == src["capture_sha256"] == original["igb_capture_sha256"]
        and len(data["reads"]) == 49,
        "source",
    )
    lim = split([v for row in data["reads"][:24] for v in row["dt"]])
    rows = []
    prefixes = []
    output = []
    corr = []
    holes = []
    for k, (row, ref, prior) in enumerate(
        zip(
            data["reads"],
            src["observer"]["delivery"],
            original["prefixes"],
            strict=True,
        ),
        1,
    ):
        ts, spans = decode_row(row, ref)
        dt = row["dt"]
        rows.append((ts, dt))
        groups = cluster(dt, lim)
        found = gaps(spans, ts, groups)
        check(not found or k == 47, "reordered")
        holes.extend(found)
        slices = [
            [
                ts[i]
                for i, (lo, hi) in enumerate(spans)
                if hi > j * 65536 and lo < (j + 1) * 65536
            ]
            for j in range(16)
        ]
        pref = slices[10]
        prefixes.append(pref)
        check(
            prior
            == {
                "span_ns": pref[-1] - pref[0],
                "max_interval_ns": max(b - a for a, b in pairwise(pref)),
                "max_events_100us": peak(pref, 100000),
            },
            "prefix replay",
        )
        c = acf(dt)
        corr.append(c)
        output.append(
            {
                "read": k,
                "events": len(ts),
                "max_ns": max(dt),
                "acf_peak_lag": c.index(max(c)) + 1,
                "internal": hist(b - a for a, b in groups[1:-1]),
                "peak_100us": peak(ts, 100000),
                "slice_peaks": [peak(s, 100000) for s in slices],
                "max_group": max(b - a for a, b in groups),
            }
        )
    for h, old in zip(holes, src["observer"]["holes"], strict=True):
        check(
            all(
                h[key] == old[key] for key in ("size_B", "first_fill_ns", "complete_ns")
            )
            and h["offset"] + src["observer"]["delivery"][46]["range_B"][0]
            == old["start"],
            "hole",
        )
    return {
        "plan_sha256": PLAN,
        "threshold_ns": lim,
        "reads": output,
        "holes": holes,
        "read_events": sum(r["events"] for r in output),
        "other_events": src["observer"]["data_events"]
        - sum(r["events"] for r in output),
        "controls_prefix_max_gap_median_ns": median(
            x["max_interval_ns"]
            for i, x in enumerate(original["prefixes"], 1)
            if i != 47
        ),
        "prefix_peaks": {str(w): hist(peak(t, w) for t in prefixes) for w in WINDOWS},
        "slice_100us": [hist(r["slice_peaks"][k] for r in output) for k in range(16)],
        "wire_only": {str(w): w // FRAME + 1 for w in WINDOWS},
        "window_peaks": {str(w): hist(peak(t, w) for t, _ in rows) for w in WINDOWS},
        "clustering": {
            str(v): summary(rows, v, v == lim)
            for v in (2000, 4000, 8000, lim, 16000, 32000, 64000, 100000)
        },
        "early": summary(rows[:24], lim, True),
        "late": summary(rows[24:], lim, True),
        "max_gap_median_ns": median(r["max_ns"] for r in output),
        "prefix_max_gap_median_ns": median(
            x["max_interval_ns"] for x in original["prefixes"]
        ),
        "frame_ns": FRAME,
        "lag_median_ns": {
            str(n): median(t[i] - t[i - n] for t, _ in rows for i in range(n, len(t)))
            for n in (15, 16)
        },
        "acf_median": list(map(median, zip(*corr, strict=True))),
        "acf_best_lag": hist(r["acf_peak_lag"] for r in output),
    }
