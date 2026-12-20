# SPDX-License-Identifier: GPL-3.0-or-later
"""BUS-01: simultaneous work with elapsed-time limits and coarse NIC markers."""
import argparse
import json
from pathlib import Path
from statistics import median

from .study import check, unique, MIB
from .coactivity import interval, metrics

TICK = 10_000_000  # 0.01 s, precision of NAS /proc/uptime


def intersection(row):
    """Bound intersection without subtracting uptime from monotonic.

    All precisely timed tasks run inside the outer uptime samples. Uptime
    advances by at least the monotonic duration. Thus the common interval
    can lose at most the available margin after the NIC ends, after
    subtracting the known tail. The launch barrier excludes head loss.
    """
    tasks = row["tasks"]
    bounds = [interval(t) for t in tasks if t["work"] != "nic"]
    nic = next((t for t in tasks if t["work"] == "nic"), None)
    if not bounds or len(tasks) == 1:
        return None
    left = max(a for a,b in bounds)
    right = min(b for a,b in bounds)
    span = max(0, right-left)
    lo = hi = span
    if nic:
        # Bounds are relative to the outer "before" uptime stamp. The two
        # floors at each difference contribute <1 tick to either side.
        begin,end = interval(nic)
        outer = row["outer_uptime_ns"]
        check(0 <= begin < end <= outer, "uptime order")
        start = min(a for a,b in bounds)
        stop = max(b for a,b in bounds)
        if "post_tx_ns" in row:
            tx = next(t for t in tasks if t["work"] == "cesa")
            stop = max(stop,tx["end_ns"]+row["post_tx_ns"])
        check(stop-start <= outer-begin + TICK, "impossible enclosure")
        check(row["nic_begin_barrier"] is True, "missing NIC launch barrier")
        tail = max(0, outer-end + TICK - (stop-right))
        lo = max(0,span-tail)
        hi = min(span,end-begin+TICK)
    check(0 <= lo <= hi, "overlap")
    return dict(min_ns=lo,max_ns=hi)


def busy(row):
    """Delta of the first eight system counters. Idle and iowait are distinct."""
    ticks = row["cpu_ticks"]
    check(len(ticks)==8 and all(type(t) is int and t>=0 for t in ticks)
          and sum(ticks)>0, "system ticks")
    return 100 * (sum(ticks)-ticks[3]-ticks[4]) / sum(ticks)


def check_plan(table):
    """Match the two completed 12-case lanes, excluding aborted launches."""
    expected = []
    for lane in (("tx","rx","tx-cesa","tx-copy"),
                 ("sata","sata-cesa","sata-tx","sata-tx-cesa-copy")):
        for i in range(3):
            for name in lane[i:]+lane[:i]:
                expected.append((f"{name}-r{i+1}", set(name.split("-"))))
    check(len(table["samples"]) == len(expected), "missing trials")
    for row,(ident,work) in zip(table["samples"],expected,strict=True):
        names = {r["work"] if r["work"]!="nic" else row["nic"].lower() for r in row["tasks"]}
        check(row["id"]==ident and names==work, "physical plan mismatch")


def summarize(table):
    check(table["fit_allowed"] is False and table["schema"]=="bus-matrix-v1"
          and table["source_kind"]=="physical" and table["samples"], "contract")
    groups,ids = {},set()
    for trial in table["samples"]:
        check(trial["verified"] is True and trial["id"] not in ids, "invalid trial")
        ids.add(trial["id"])
        tasks = trial["tasks"]
        names = [t["work"] for t in tasks]
        check(type(trial["outer_uptime_ns"]) is int and trial["outer_uptime_ns"]>0,
              "outer window")
        check(set(names)<={"nic","sata","cesa","copy"}, "unknown task")
        check(names and len(names)==len(set(names)), "duplicate task")
        direction = trial["nic"]
        check(direction in ("none","TX","RX") and ("nic" in names)==(direction!="none"), "direction")
        for t in tasks:
            m = metrics(t)
            op = t["work"]
            if op == "nic":
                check(t["useful_B"]==24*MIB and t["cpu_ns"] is None and
                      t["start_ns"]%TICK==t["end_ns"]%TICK==0 and
                      t["end_ns"] <= trial["outer_uptime_ns"], "NIC geometry")
            elif op == "sata":
                check(55*MIB<=t["useful_B"]<=80*MIB and 10000<=m["wall_ms"]<13000,
                      "read geometry")
            else:
                check(t["useful_B"]=={"cesa":8*MIB+80,"copy":512*MIB}[op], "fixed work")
        check(("cesa" in names)==("post_tx_ns" in trial), "post-TX accounting")
        if "cesa" in names:
            check(type(trial["post_tx_ns"]) is int and trial["post_tx_ns"]>0, "post-TX clock")
        sectors = trial["sectors"]
        check(set(sectors)=={"md","member0","member1"} and
              all(type(v) is int and v>=0 for v in sectors.values()), "storage endpoints")
        key = "+".join(sorted(n if n!="nic" else direction for n in names))
        groups.setdefault(key,[]).append(trial)
    result = {}
    for key,rows in groups.items():
        check(len(rows)==3,"three rotations required")
        d = dict(ids=[r["id"] for r in rows], intersections=[intersection(r) for r in rows])
        d["system_busy_pct"] = [busy(r) for r in rows]
        d["median_busy_pct"] = median(d["system_busy_pct"])
        d["sectors_balanced"] = [r["sectors"]["md"] ==
                                 r["sectors"]["member0"]+r["sectors"]["member1"] for r in rows]
        for device in ["md","member0","member1"]:
            d[device+"_MiB"] = [t["sectors"][device]/2048 for t in rows]
        for task in rows[0]["tasks"]:
            name = task["work"]
            series = [next(t for t in r["tasks"] if t["work"]==name) for r in rows]
            d[name] = dict(useful_B=[t["useful_B"] for t in series])
            for k in metrics(task):
                values = [metrics(t)[k] for t in series]
                d[name][k] = None if None in values else median(values)
        result[key] = d
    return dict(fit_allowed=False, groups=result, dma_busy_ns=None, ram_bus_B=None)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("samples", type=Path)
    opt = cli.parse_args()
    data = json.loads(opt.samples.read_text(),object_pairs_hook=unique)
    check_plan(data)
    print(json.dumps(summarize(data), allow_nan=False,indent=2))
