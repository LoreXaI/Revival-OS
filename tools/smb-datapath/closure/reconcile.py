# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent arithmetic and sample coverage checks on public closure rows."""
from collections import Counter
import argparse
from pathlib import Path
import math
import json

import pairs
import reduce as r
from reduce import require


def measured(row):
    """Check primary metrics from raw observations without the reducer functions."""
    timed = row["stage"] != "fixed"
    if timed:
        progress = row["smb_progress"]
        total = progress[-1][1] if progress else 0
        stamps = [0, *(t for t, _ in progress), row["smb_duration_ns"]]
        maximum = max(y-x for x,y in zip(stamps,stamps[1:]))
        require(total == row["smb_bytes"] and maximum == row["smb_max_pause_ns"], "prefix or pause")
    else:
        require(sum(g["sink_bytes"] for g in row["gets"]) == row["smb_bytes"], "fixed sink")
    latencies = sorted(s["latency_ns"] for s in row["dashboard"] if s["latency_ns"] is not None)
    rank = len(latencies)-len(latencies)//20
    require(row["dashboard_count"] == len(latencies) and
            row["dashboard_p95_ns"] == (latencies[rank-1] if rank else None), "dashboard rank")
    def busy(point):
        cpu = point["cpu_ticks"]
        return sum(cpu[:7])-cpu[3]-cpu[4]
    require((busy(row["after"])-busy(row["before"]))*10000000 == row["counter_busy_ns"], "busy")
    if row["stage"] == "fixed":
        a,b = row["worker"]["points"]
        require(sum(b[k]-a[k] for k in ("user","system"))*10000000 == row["worker_cpu_ns"], "worker")
    elif "child_group" in row:
        samples = row["closure"]["samples"]
        records = row["child_group"]["records"]
        high = max(a["master_rss_kib"]+sum(task["VmRSS"] for task in b["children"])
                   for a,b in zip(samples,records,strict=True))
        require(high == row["closure"]["sampled_group_max_rss_kib"], "group peak")


def audit(groups):
    report = pairs.report(groups)
    seen, attempts = [], Counter()
    complete = []
    for rows, session in zip(groups, report["sessions"],strict=True):
        attempts.update(row["status"] for row in rows)
        for row in rows:
            if row["status"] != "interrupted":
                measured(row)
                seen.append((row["start_ns"],row["end_ns"]))
        for p in session["pairs"]:
            keys = p["comparison"].split("-")
            members = [r for r in rows if r["pair_id"] == p["pair_id"]]
            eligible = len(members) == 2 and all(r["status"]=="success" and r["integrity"] is True
                                                and r["coverage_ns"] == 60000000000 for r in members)
            require((p["delta"] is not None) == (eligible and not p["observed"]), "ineligible pair")
            if p["delta"] is None:
                continue
            delta = {}
            for k in ("smb_bytes","nfs_bytes","smb_max_pause_ns","dashboard_p95_ns"):
                vals = [m[k] for m in members]
                if None in vals:
                    require(p["delta"][k] is None,"missing observation")
                    continue
                delta[k] = sum(m[k] * (1 if m["closure"]["plan"]["arm"]==keys[0] else -1)
                               for m in members)
                require(delta[k] == p["delta"][k],"signed pair")
            complete.append((session["batch_id"],session["load"],p["comparison"],p["order"],delta))
    seen.sort()
    require(all(b<=c for (_,b),(c,_) in zip(seen,seen[1:])), "overlapping client windows")
    for item in report["paired"]:
        samples = [delta for batch,load,comparison,order,delta in complete if
                   (item["session"]==batch or (item["session"]=="all" and batch!=pairs.CONFIRM))
                   and item["load"]==load and item["comparison"]==comparison
                   and item["order"] in (order,"all")]
        for k in ("smb_bytes","nfs_bytes","smb_max_pause_ns","dashboard_p95_ns"):
            v = sorted(s[k] for s in samples if k in s)
            if not v:
                require(k not in item["metrics"],"unknown median")
                continue
            n=len(v)
            med=(v[(n-1)//2]+v[n//2])/2
            stat=item["metrics"][k]
            require((stat["n"],stat["low"],stat["high"]) == (n,v[0],v[-1])
                    and math.isclose(stat["median"],med,rel_tol=0,abs_tol=0), "paired range")
    return dict(attempts=dict(attempts), windows_checked=len(seen), performance_pairs=len(complete),
                summary_groups=len(report["paired"]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folders", type=Path, nargs="+")
    print(json.dumps(audit([r.load(folder) for folder in parser.parse_args().folders]),sort_keys=True))
