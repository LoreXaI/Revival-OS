# SPDX-License-Identifier: GPL-3.0-or-later
"""One-core replay of historical idle task trains, before observing b9."""
import argparse
import hashlib
import json
from pathlib import Path
from statistics import median

from ..sweep import Clock, Slice
from . import reduce

INDEX = "ccc40aa8a182cc2712708efd68a479333b178b5bfce26ffbc712348078cabf87"
IDLE = "5124d1e3008f6d7a087f01ea777a6582eb8bc0de5aa8bb5872dd878dc2346b6d"
NS = 10**9
PROFILES = ("standby", "near", "offset")


def pinned(path, digest):
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError("historical input changed")
    return json.loads(raw)


def extract(archives, index, physical):
    ref = pinned(index, INDEX)
    old = pinned(physical, IDLE)
    anchors = {name: old[name]["quiet_and_tail"] for name in ("spinning", "standby")}
    traces = {}
    for key in PROFILES:
        case = key + "-fan"
        expected = ref["cases"][case]
        data = reduce.analyze(archives/case, 2047, True, fan_reads=True)
        pair = [data["console_sha256"], data["trace_sha256"]]
        if pair != expected["console_trace_sha256"] or data["creation_deltas"][-1] != expected["tasks"]:
            raise ValueError(case)
        traces[key] = dict(source=pair, web=expected["web"], pic=expected["pic_cycles"],
                           rows=data["windows"]["300"], tasks=expected["tasks"],
                           refresh=data["exec_by_service"]["discovery"]["revival-discovery"],
                           bins=[sum(col) for col in zip(*data["birth_bins"].values(), strict=True)])
    return dict(index=INDEX, idle=IDLE, pins=ref["arm_pins"]["fan"], anchors=anchors, traces=traces)


def simulate(anchor, bins, cost_ms):
    # Subtract the work already present in the 11 s anchor before adding the new train.
    residual = (anchor["busy_ticks"]*10 - cost_ms*anchor["task_creations"])*10**6
    if residual < 0 or sum(anchor["system_ticks"]) != 1100:
        raise ValueError("invalid anchor")
    clock = Clock()
    series = []
    for i, count in enumerate(bins):
        load = residual*(i+1)//11 - residual*i//11 + cost_ms*10**6*count
        clock.submit("background", "task", lambda: Slice(load, 0, lambda: None))
        before = clock.totals["task"]
        clock.run((i+1)*NS)
        series.append(clock.totals["task"]-before)
    if clock.current or clock.ready or clock.stopped:
        raise ValueError("unfinished work")
    windows = [sum(series[i:i+11])*100/(11*NS) for i in range(len(series)-10)]
    return dict(mean_pct=round(100*sum(series)/(NS*len(bins)), 5),
                moving_11s_min_median_max_pct=[round(x, 5) for x in
                                              (min(windows), median(windows), max(windows))])


def report(data):
    if data["index"] != INDEX or data["idle"] != IDLE or set(data["traces"]) != set(PROFILES):
        raise ValueError("design")
    profiles = {}
    for label, run in data["traces"].items():
        bins = run["bins"]
        rows = run["rows"]
        if (len(bins) != 300 or any(type(x) is not int or x < 0 for x in bins)
                or sum(bins) != run["tasks"] or sum(sum(r[:2]) for r in rows.values()) != sum(bins)):
            raise ValueError("task accounting")
        anchor = data["anchors"]["standby" if label == "standby" else "spinning"]
        runtime = sum(r[5] for r in rows.values())
        profiles[label] = dict(tasks=sum(bins), tasks_s=round(sum(bins)/300, 5),
                               guest_runtime_ns=runtime,
                               guest_share_pct={k:round(r[5]*100/runtime, 4) for k,r in rows.items()},
                               common_anchor_pct=simulate(data["anchors"]["standby"], bins, 1)["mean_pct"],
                               scenario_ms={str(k):simulate(anchor, bins, k) for k in (0, 1, 3)})
    return dict(target="b9f89c0c", duration_s=300, fit_allowed=False, central_ms=1,
                primary="standby", comparison="busy excluding idle and iowait / first 8 ticks, tasks/s",
                profiles=profiles)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("inputs", type=Path)
    parser.add_argument("--extract", nargs=3, type=Path, metavar=("ARCHIVES", "INDEX", "PHYSICAL"))
    args = parser.parse_args()
    if args.extract:
        with args.inputs.open("x") as f:
            json.dump(extract(*args.extract), f, sort_keys=True, indent=2)
            f.write("\n")
    print(json.dumps(report(json.loads(args.inputs.read_bytes())), indent=2, sort_keys=True))
