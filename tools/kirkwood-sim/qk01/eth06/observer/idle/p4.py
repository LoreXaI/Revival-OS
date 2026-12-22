# SPDX-License-Identifier: GPL-3.0-or-later
"""SYS-01 P4 pre-data sensitivity. Never fits the frozen CPU model."""
from itertools import product
import json
from pathlib import Path
import sys

P3 = "7105abaa7f92ed3f1db9bbc164aa377a365ee9656e057751953db348b3c4ad98"
P4 = "c889f666edbdf3b580593174d07b55236017b86d9caf1a038c48e843d24ae276"


def predict(data):
    a, b, c = data["p012"]
    if data["profile"]["base"] != P3 or data["profile"]["replicas"] != [P4, P4]:
        raise ValueError("unqualified root")
    for i, row in enumerate((a, b, c)):
        if not (row["mode"].startswith(f"P{i}") and "automount-only" in row["mode"]
                and row["zero_block_io_wakes_and_smart_attempts"]
                and row["zero_nfs_rpc_and_procedures"]
                and row["natural_power_probes_delta"] == [9, 9]):
            raise ValueError("incompatible reference")
    g = data["guest"]
    old, new = (g["storage"][k] for k in ("shell-03", "dynamic-02"))
    if old["totals"] != new["totals"] or old["refused"] != new["refused"]:
        raise ValueError("power or veto drift")
    rows = g["discovery"]["results"]
    if [x["name"] for x in rows] != ["stock", "helper", "helper", "stock"]:
        raise ValueError("discovery order")
    def saved(field):
        return sum((1 if x["name"] == "stock" else -1)*x[field] for x in rows)/(2*g["discovery"]["cycles"])
    def pct(x):
        return 100*x["busy_ticks"]/x["all_ticks"]
    # Independent contributions under additivity. Do not feed any P3/P4 outcomes back.
    baseline = pct(c) + (pct(b)-pct(a))
    tasks = c["tasks"] + b["tasks"] - a["tasks"]
    # Scale the work formerly attributed to web supervision by the observed
    # matched P0/P2 contrast. This is a sensitivity proxy, not a per-fork cost.
    web_pp = pct(a)-pct(c)
    proxy = web_pp/(a["tasks"]-c["tasks"])
    health = old["standby"]["means"]["processes"]-new["standby"]["means"]["processes"]
    disc = saved("tasks")
    def point(samples, checks, transfer):
        reduction = health*samples + disc*checks
        return dict(samples=samples, checks=checks, transfer=transfer,
                    busy_pct=round(baseline-reduction*proxy*transfer, 6),
                    tasks_300=tasks-reduction, tasks_s=round((tasks-reduction)/300, 6))
    grid = [point(*v) for v in product((5, 8, 9, 10), (17, 18, 19), (0, .5, 1, 1.5))]
    return dict(schema="sys01-p4-predata-v1", candidate=P4, fit_allowed=False,
                uses_p3_or_p4_physical=False, idle_seconds=300,
                proxy_pp_per_suppressed_task=proxy, delta_per_health=health,
                delta_per_discovery=disc, proxy_p3=dict(busy_pct=baseline, tasks_300=tasks),
                center=point(8,18,1), sensitivity=grid,
                range_by_metric={k:[min(v[k] for v in grid), max(v[k] for v in grid)]
                                 for k in ("busy_pct","tasks_300","tasks_s")},
                scope="standby, automount only, no I/O, no NFS RPC, no wake or SMART attempts",
                comparison="signed error observed minus predicted, P4-P3 if available, otherwise no paired claim",
                conditions=["same image and services", "valid protection endpoints",
                            "no unplanned wake", "no freshness or recovery regression"],
                limitation="one block per image, no probability interval, no isolated treatment effect")


if __name__ == "__main__":
    print(json.dumps(predict(json.loads(Path(sys.argv[1]).read_text())), indent=2, sort_keys=True))
