# SPDX-License-Identifier: GPL-3.0-or-later
"""BUS-01. Coactivity on a shared monotonic clock, with separate CPU accounting."""
import argparse
import json
from pathlib import Path
from statistics import median

from .study import MIB, check, unique


def interval(record):
    start, end = record["start_ns"], record["end_ns"]
    check(type(start) is int and type(end) is int and 0 <= start < end, "clock bounds")
    return start, end


def common(*records):
    """Intersection of ALL participants, not a sum of pairwise intersections."""
    check(len(records) >= 2, "participants")
    starts, ends = zip(*(interval(r) for r in records))
    span = max(0, min(ends) - max(starts))
    return dict(overlap_ns=span, coverage=[span/(b-a) for a,b in zip(starts, ends)])


def copy_cpu_window(tx, copy):
    """Single-core bounds assuming exact samples of two distinct contexts.

    At most the time outside TX can be spent on copying outside TX. In the
    shared span the copy can use at most the time not used by the TX thread.
    These are conditional bounds. CPU clocks and wall clocks are not atomic.
    """
    check(tx["cpu_scope"] == "thread" and copy["cpu_scope"] == "process", "CPU contexts")
    span = common(tx, copy)["overlap_ns"]
    first, second = tx["cpu_ns"], copy["cpu_ns"]
    tx_wall = tx["end_ns"] - tx["start_ns"]
    copy_wall = copy["end_ns"] - copy["start_ns"]
    if first is None or second is None:
        return None
    low = max(0, second - (copy_wall - span))
    high = min(second, span, tx_wall - first)
    if low > high:
        return dict(consistent=False)
    return dict(consistent=True, lower_ns=low, upper_ns=high)


def metrics(record):
    start, end = interval(record)
    size, cpu = record["useful_B"], record["cpu_ns"]
    check(type(size) is int and size > 0, "useful work")
    check(cpu is None or (type(cpu) is int and cpu >= 0), "CPU scope")
    return dict(cpu_fraction=None if cpu is None else cpu/(end-start),
                wall_ms=(end-start)/1e6, useful_MiB_s=size*1e9/MIB/(end-start),
                cpu_ns_per_B=None if cpu is None else cpu/size)


def compare(values, reference):
    """Per-workload ratios of medians. Reference and concurrent trials are unpaired."""
    check(values and reference, "missing reference")
    check(len({(v["work"], v["useful_B"], v["cpu_scope"]) for v in values + reference}) == 1,
          "workload mismatch")
    out = {}
    for key in metrics(values[0]):
        series = [[metrics(v)[key] for v in group] for group in (reference, values)]
        if any(None in group for group in series):
            out[key] = None
            continue
        base, concurrent = map(median, series)
        out[key] = dict(isolated=base, concurrent=concurrent,
                        ratio=concurrent/base if base else None,
                        concurrent_range=[min(series[1]), max(series[1])])
    return out


def reduce(data):
    check(data["schema"] == "bus-pairs-v1" and data["fit_allowed"] is False
          and data["source_kind"] == "physical", "contract")
    controls = data["controls"]
    jobs = data["concurrent"]
    check(controls and jobs, "missing measurements")
    ids = set()
    grouped = {}
    for item in controls + jobs:
        check(item["id"] and item["id"] not in ids, "duplicate trial")
        ids.add(item["id"])
        runs = item["runs"]
        check(item["verified"] is True and runs, "unverified trial")
        if any(r["work"].startswith("tx-") for r in runs):
            check(runs[0]["work"].startswith("tx-") and
                  sum(r["work"].startswith("tx-") for r in runs) == 1 and
                  type(item.get("after_tx_ns")) is int and item["after_tx_ns"] > 0 and
                  type(item.get("after_tx_cpu_ns")) is int and item["after_tx_cpu_ns"] >= 0,
                  "missing or ambiguous post-TX")
        for record in runs:
            metrics(record)
            check(set(record) == {"work","start_ns","end_ns","cpu_ns","useful_B","cpu_scope"},
                  "unexpected field")
            check(bool(record["work"]) and bool(record["cpu_scope"]), "identity")
    bases = {}
    for item in controls:
        check(len(item["runs"]) == 1, "control")
        work = item["runs"][0]
        bases.setdefault(work["work"], []).append(work)
    for item in jobs:
        runs = item["runs"]
        names = tuple(r["work"] for r in runs)
        check(len(set(names)) == len(names) and set(names) <= bases.keys(), "control missing")
        grouped.setdefault(names, []).append(item)
    result = []
    for names, trials in grouped.items():
        valid, overlaps = [], []
        for t in trials:
            joint = common(*t["runs"])
            if "after_tx_ns" in t:
                first = t["runs"][0]
                duration = t["after_tx_ns"]
                check(first["work"].startswith("tx-") and type(duration) is int and duration > 0,
                      "post-TX duration")
                follow = dict(start_ns=first["end_ns"], end_ns=first["end_ns"]+duration)
                joint["after_tx"] = {r["work"]:common(follow,r) for r in t["runs"][1:]}
                joint["copy_cpu_bounds"] = {
                    r["work"]:copy_cpu_window(first,r) for r in t["runs"][1:]
                    if r["work"] in ("copy","copy-32") and r["cpu_scope"] == "process"}
                joint["within_tx"] = all(first["start_ns"] <= r["start_ns"]
                                         and r["end_ns"] <= first["end_ns"] for r in t["runs"][1:])
            overlaps.append(dict(id=t["id"], **joint))
            if joint["overlap_ns"]:
                valid.append(t)
        result.append(dict(order=names, overlaps=overlaps, n_overlap=len(valid),
                           reference_counts={name:len(bases[name]) for name in names},
                           comparisons={name:compare([t["runs"][i] for t in valid], bases[name])
                                        for i,name in enumerate(names)} if valid else None))
    return dict(fit_allowed=False, concurrent=result, dma_busy_ns=None, ram_bus_B=None)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("samples", type=Path)
    opt = cli.parse_args()
    print(json.dumps(reduce(json.loads(opt.samples.read_text(), object_pairs_hook=unique)),
                     allow_nan=False, indent=2))
