# SPDX-License-Identifier: GPL-3.0-or-later
"""RR-LBA sensitivity on aligned reads. No guest or physical timings."""
from dataclasses import asdict, replace
from hashlib import sha256
from pathlib import Path

from core.lab import percentile
from raid1read.mech.model import Case, M, duration, run


def overlap(intervals, end):
    """Union and intersection of the two sets of half-open intervals."""
    events = []
    for disk, a, b in intervals:
        if disk not in (0, 1) or not 0 <= a < b:
            raise ValueError("invalid member interval")
        if a < end:
            events.extend(((a, disk, 1), (min(b, end), disk, -1)))
    active = [0, 0]
    both = union = last = 0
    for at, disk, delta in sorted(events):
        if all(active):
            both += at - last
        if any(active):
            union += at - last
        active[disk] += delta
        last = at
    return dict(both_ns=both, union_ns=union,
                ppm_of_union=both * 10**6 // union if union else None,
                ppm_of_delivery=both * 10**6 // end)


def scenario(c):
    # The legacy engine can split at region boundaries. Restrict its use to
    # geometries where every request is already aligned and remains whole.
    c.validate()
    if (len(c.rates) != 2 or c.policy not in ("single", "region") or
            c.zone_pct != 100 or c.warm or c.grow or c.pressure_after or
            any(v % c.request for v in (c.extent, c.gap, c.origin, c.region,
                c.size, c.stop, c.seek_after, c.seek_jump, M))):
        raise ValueError("outside aligned model")
    trace = []
    result = run(c, trace)
    end = result["end_ns"]
    used = [i for i in trace if i.consume]
    if any(i.length != c.request or i.disk != (
            (i.lba // c.region) % 2 if c.policy == "region" else 0) for i in trace):
        raise ValueError("split or wrong member")
    def span(field):
        return overlap(((i.disk, getattr(i, field), i.done) for i in used), end)
    # The tail of each media interval transfers requested bytes at a constant
    # speed. Exclude seek, rotation, setup, skip, other reader and unused bytes.
    data = overlap(((i.disk, i.media_end - duration(i.length, c.rates[i.disk]),
                     i.media_end) for i in used), end)
    last = [None, None]
    jumps = [0, 0]
    watermark = early = late = 0
    marks = []
    for i in used:  # file offset order, independent of completion order
        if last[i.disk] is not None and last[i.disk] != i.lba:
            jumps[i.disk] += 1
        last[i.disk] = i.lba + i.length
        if i.done < watermark:
            early += i.length
            late = max(late, watermark - i.done)
        watermark = max(watermark, i.done)
        if (i.offset + i.length) % M == 0:
            marks.append(i.consume)
    tail = [b - a for a, b in zip(marks, marks[1:])]
    # With exactly 16 probe samples nearest-rank p95 and p99 both equal max.
    if result["rival_n"] not in (0, 16):
        raise ValueError("unexpected rival population")
    return dict(
        **{k: result[k] for k in ("MiB_s", "cpu_us_MiB", "commands", "sectors",
            "end_ns", "drain_ns", "stall_ns", "waste_KiB", "seek", "rival_n")},
        probe_max_ns=result["rival_p95_ns"], issue=span("issue"), tags=span("start"),
        data=data, jumps=jumps, ready_out_of_order_KiB=early,
        max_prefix_delay_ns=late, last_useful_done_ns=watermark,
        first_ns=marks[0], tail_ns=[percentile(tail, p) for p in (50, 95, 99, 100)])


def pair(c):
    a = scenario(replace(c, policy="single"))
    b = scenario(replace(c, policy="region"))
    # Delivery time = sum of requested media times - their overlap + time
    # with neither member transferring useful bytes. A has zero overlap.
    def summed(r):
        return r["data"]["union_ns"] + r["data"]["both_ns"]
    def outside(r):
        return r["end_ns"] - r["data"]["union_ns"]
    extra = summed(b) - summed(a)
    uncovered = outside(b) - outside(a)
    threshold = extra + uncovered
    saving = b["data"]["both_ns"] - threshold
    if a["data"]["both_ns"] or saving != a["end_ns"] - b["end_ns"]:
        raise ArithmeticError("time balance")
    return dict(single=a, rr=b, delta_data_ns=extra, delta_outside_ns=uncovered,
                break_even_ns=threshold, saved_ns=saving)


def suite():
    base = Case()
    options = {
        "base": {}, "small": dict(window=128), "half": dict(window=512),
        "one": dict(window=M), "four": dict(window=4*M),
        "slow_second": dict(rates=(80, 40)), "slow_first": dict(rates=(40, 80)),
        "reader": dict(reader=30), "skip": dict(cache=4*M),
        "fragmented": dict(extent=M, gap=3*M),
        "alias": dict(extent=4*M, gap=4*M),
        "jump": dict(seek_after=131*M, seek_jump=64*M),
        "pause_second": dict(outage_ms=250),
        "probe": dict(background="probe"), "probe_one": dict(background="probe", window=M),
        "stop1": dict(stop=M), "stop16": dict(stop=16*M),
        "stop16_cmd64": dict(stop=16*M, request=64),
        "tiny": dict(region=128),
    }
    # Discrete grid with no interpolation. Total reposition penalty includes rotation.
    for cost in (0, 2, 5, 15, 20, 25, 30, 40, 50, 52, 60):
        options[f"cost{cost}"] = dict(seek_ms=cost, rotation_ms=0)
    root = Path(__file__).resolve().parents[2]
    return dict(schema="diag-v3-hdd-1", fit_allowed=False, synthetic=True,
                defaults=asdict(base), units="KiB, MiB/s, 512 B sectors, ns unless suffixed",
                sources={name: sha256((root / name).read_bytes()).hexdigest() for name in
                         ("raid1read/mech/model.py", "raid1read/md/RR-LBA.patch",
                          "core/lab.py", "profiles/costs.json", "diagv3/hdd/__init__.py")},
                cases={k: dict(options=v, **pair(replace(base, **v))) for k, v in options.items()})
