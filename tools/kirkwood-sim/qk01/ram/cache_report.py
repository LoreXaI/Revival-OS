# SPDX-License-Identifier: GPL-3.0-or-later
"""Reduce one complete qk-cache-v1 sequence. No cache or DRAM identification."""
import argparse
import json
import math
from pathlib import Path
from statistics import median

MIB = 1 << 20
CHASE_KIB = (4, 8, 16, 32, 64, 128, 256, 512, 1024, 2048, 8192)
COPY_B = (64, 1500, 4096, 122880, MIB)
OFFSETS = ((0, 0), (0, 1), (1, 1))
REPLICAS = (1, 2, 3)
COUNTERS = ("minflt", "majflt", "nvcsw", "nivcsw")
INTEGERS = ("replica", "seed", "size_B", "span_B", "src_offset", "dst_offset", "stride_B",
            "accesses", "logical_B", "traffic_B", "start_ns", "end_ns", "wall_ns",
            "cpu_start_ns", "cpu_end_ns", "cpu_ns", *COUNTERS)
FIELDS = set(INTEGERS) | {"schema", "operation", "verified", "ns_per_access"}


def plan():
    cases = [("chase", size) for size in CHASE_KIB]
    cases += [("copy", size, src, dst) for size in COPY_B for src, dst in OFFSETS]
    steps = []
    for replica in REPLICAS:
        shift = (replica - 1) * 9
        for position, case in enumerate(cases[shift:] + cases[:shift], 1):
            steps.append(dict(id=f"c{replica}-{position:02}", argv=list(map(str, (*case, replica)))))
    return dict(steps=steps)


def check(valid, error):
    if not valid:
        raise ValueError(error)


def validate(step, row, *, offsets=OFFSETS, replicas=REPLICAS):
    """Check a single observation against the trusted argument vector."""
    check(type(row) is dict and row.keys() == FIELDS, "cache probe fields")
    check(row["schema"] == "qk-cache-v1" and row["verified"] is True, "cache probe failed")
    check(all(type(row[k]) is int and 0 <= row[k] < 2**64 for k in INTEGERS), "counter")
    size, replica, op = row["size_B"], row["replica"], row["operation"]
    src, dst = row["src_offset"], row["dst_offset"]
    check(replica in replicas and row["seed"] == replica, "replica")
    if op == "chase":
        check(size in {k * 1024 for k in CHASE_KIB} and src == dst == 0, "chain geometry")
        argv = [op, str(size // 1024), str(replica)]
        span, stride, count = size, 32, MIB
        useful = traffic = count * 4
    else:
        check(op == "copy" and size in COPY_B and (src, dst) in offsets, "copy geometry")
        argv = [op, str(size), str(src), str(dst), str(replica)]
        span, stride, count = 4 * MIB, (size + 63) // 64 * 64, (8 * MIB + size - 1) // size
        useful = count * size
        traffic = 2 * useful
    check(argv == step["argv"], "unexpected probe arguments")
    check((row["span_B"], row["stride_B"], row["accesses"]) == (span, stride, count),
          "probe geometry")
    check(row["logical_B"] == useful and row["traffic_B"] == traffic, "byte accounting")
    check(row["end_ns"] - row["start_ns"] == row["wall_ns"] > 0 and
          row["cpu_end_ns"] - row["cpu_start_ns"] == row["cpu_ns"] > 0, "clock span")
    ratio = row["ns_per_access"]
    check(type(ratio) in (float, int) and 0 <= ratio < 2**64 and
          math.isclose(ratio, row["wall_ns"] / count, rel_tol=0, abs_tol=0.500001e-6),
          "reported access cost")
    check(row["majflt"] == 0, "major fault inside timed window")


def spread(values):
    values = list(values)
    return dict(by_replica=values, median=median(values), minimum=min(values), maximum=max(values))


def ratio(rows, key, units, scale=1):
    """Preserve both the distribution and the pooled ratio of sums."""
    result = spread(r[key] * scale / r[units] for r in rows)
    result["pooled"] = sum(r[key] for r in rows) * scale / sum(r[units] for r in rows)
    return result


def compare(before, after):
    """Differences are paired by replica. No ratio of cell medians."""
    pairs = list(zip(before["by_replica"], after["by_replica"], strict=True))
    return dict(delta=spread(b - a for a, b in pairs),
                change_pct=spread(100 * (b - a) / a for a, b in pairs),
                increased=sum(b > a for a, b in pairs))


def reduce(rows):
    steps = plan()["steps"]
    check(type(rows) is list and len(rows) == len(steps), "incomplete or excess sequence")
    groups = {}
    last = -1
    for step, row in zip(steps, rows):
        validate(step, row)
        check(row["start_ns"] >= last, "overlap or clock reversal")
        last = row["end_ns"]
        key = row["operation"], row["size_B"], row["src_offset"], row["dst_offset"]
        groups.setdefault(key, []).append(row)
    chase, copies, transitions = [], [], []
    for (op, size, src, dst), group in sorted(groups.items()):
        check(tuple(r["replica"] for r in group) == REPLICAS, "missing or repeated replica")
        counters = {k:sum(r[k] for r in group) for k in COUNTERS}
        if op == "chase":
            cell = dict(size_KiB=size // 1024, counters=counters,
                        wall_ns_per_access=ratio(group, "wall_ns", "accesses"),
                        cpu_ns_per_access=ratio(group, "cpu_ns", "accesses"))
            if chase:
                previous = chase[-1]
                transitions.append(dict(from_KiB=previous["size_KiB"], to_KiB=cell["size_KiB"],
                                        **{k:compare(previous[k], cell[k])
                                           for k in ("wall_ns_per_access", "cpu_ns_per_access")}))
            chase.append(cell)
        else:
            aligned = groups[op, size, 0, 0]
            cell = dict(size_B=size, src_offset=src, dst_offset=dst, counters=counters,
                        cpu_ns_per_B=ratio(group, "cpu_ns", "logical_B"),
                        useful_MiB_s=ratio(group, "logical_B", "wall_ns", 1e9/MIB))
            if src or dst:
                cell["vs_aligned"] = dict(
                    cpu_ns_per_B=compare(ratio(aligned, "cpu_ns", "logical_B"), cell["cpu_ns_per_B"]),
                    useful_MiB_s=compare(ratio(aligned, "logical_B", "wall_ns", 1e9/MIB),
                                         cell["useful_MiB_s"]))
            copies.append(cell)
    return dict(schema="qk-cache-summary-v1", fit_allowed=False, cache_levels=None,
                measured_dram_MiB_s=None, replicas=list(REPLICAS), observations=len(rows),
                chase=chase, adjacent=transitions, copy=copies)


def unique(pairs):
    check(len(dict(pairs)) == len(pairs), "duplicate JSON key")
    return dict(pairs)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("rows", type=Path, nargs="?", help="ordered probe JSONL, omit to print plan")
    options = cli.parse_args()
    result = plan() if options.rows is None else reduce([
        json.loads(line, object_pairs_hook=unique) for line in options.rows.read_text().splitlines()])
    print(json.dumps(result, indent=2, allow_nan=False))
