# SPDX-License-Identifier: GPL-3.0-or-later
"""Replay the descriptive H3 transfer check, separately from the original P4 plan."""
from hashlib import sha256
import json
from pathlib import Path
import sys

from . import h3_idle, p4


def compare(row, p3, forecast, composition):
    lo, hi = row["duration_bounds_ns"]
    if not (row["status"] == "admitted" and row["profile"] == "P4-DERIVED"
            and row["mode"] == "P4-DERIVED, natural standby, automount-only"
            and row["p1_sha256"] == composition["p1_sha256"] != forecast["candidate"]
            and row["candidate"] == composition["source"]
            and row["p3_observation_sha256"] == p3["source"] and p3["profile"] == "P3"
            and row["fit_allowed"] is False and row["scored"] is False
            and 299900000000 <= lo <= hi <= 300100000000
            and all(row[k] is True for k in (
                "mount_context_unchanged", "zero_block_io_wakes_and_smart_attempts",
                "zero_nfs_rpc_and_procedures", "eof_verified", "protection_edges_ok"))):
        raise ValueError("outside the admitted descriptive comparison")
    ticks, tasks = row["system_ticks"], row["tasks"]
    if any(type(n) is not int or n < 0 for n in [*ticks, tasks]) or not sum(ticks):
        raise ValueError("invalid counters")
    user, nice, system, idle, wait, irq, softirq, steal = ticks
    busy = user + nice + system + irq + softirq
    pct = 100 * busy / sum(ticks)
    if (busy, sum(ticks), pct) != (row["busy_ticks"], row["all_ticks"], row["cpu_pct"]):
        raise ValueError("counter mismatch")
    center = forecast["center"]
    bounds = forecast["range_by_metric"]

    def delta(cpu_ref, tasks_ref):
        return dict(cpu_pp=round(pct - cpu_ref, 6), tasks=tasks - tasks_ref,
                    relative_cpu_pct=round(100 * (pct / cpu_ref - 1), 6),
                    relative_tasks_pct=round(100 * (tasks / tasks_ref - 1), 6))

    return dict(schema="sys01-p4-transfer-v1", id=row["id"], p1_sha256=row["p1_sha256"],
                forecast_p1_sha256=forecast["candidate"], fit_allowed=False, scored=False,
                same_image=False, descriptive_only=True, cpu_pct=pct, tasks=tasks,
                tasks_per_s_nominal=tasks / forecast["idle_seconds"],
                minus_p3=delta(p3["cpu_pct"], p3["tasks"]),
                minus_original_center=delta(center["busy_pct"], center["tasks_300"]),
                inside_sensitivity={k: bounds[k][0] <= v <= bounds[k][1]
                                    for k, v in (("busy_pct", pct), ("tasks_300", tasks))},
                below_p3_observed=dict(cpu=pct < p3["cpu_pct"], tasks=tasks < p3["tasks"]),
                below_p3_proxy=dict(cpu=center["busy_pct"] < forecast["proxy_p3"]["busy_pct"],
                                    tasks=center["tasks_300"] < forecast["proxy_p3"]["tasks_300"]))


def replay(root):
    def read(name):
        return json.loads((root / name).read_bytes())

    plan = read("idle-phase-v1/p4-input.json")
    forecast = root / "idle-phase-v1/p4-forecast.json"
    row = read("p4-derived-v1/observation.json")
    if (sha256(forecast.read_bytes()).hexdigest() != row["forecast_sha256"]
            or p4.predict(plan) != json.loads(forecast.read_bytes())):
        raise ValueError("changed forecast")
    previous = h3_idle.compare(read("web-storage-h3-v1/observations.json"),
                               read("web-storage-v1/forecast.json"), plan)
    if previous != read("web-storage-h3-v1/comparison.json"):
        raise ValueError("changed historical comparison")
    return compare(row, previous["observations"][-1], json.loads(forecast.read_bytes()),
                   read("reconnect-v1/composition.json"))


if __name__ == "__main__":
    print(json.dumps(replay(Path(sys.argv[1])), indent=2))
