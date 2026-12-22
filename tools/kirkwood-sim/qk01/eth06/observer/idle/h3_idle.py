# SPDX-License-Identifier: GPL-3.0-or-later
"""Replay the four admitted, fixed-order standby observations without fitting."""
import json
from pathlib import Path
import sys


def compare(rows, forecast, p4_input):
    profiles = ["P0", "P1", "P2", "P3"]
    if forecast["profile_order"] != profiles or len(rows) != len(profiles):
        raise ValueError("expected the frozen P0-P3 plan")
    expected = forecast["reference"]
    observations = []
    for i, (name, row) in enumerate(zip(profiles, rows)):
        lo, hi = row["duration_bounds_ns"]
        if not (row["status"] == "admitted" and row["mode"].split(",")[0].split()[0] == name
                and row["mode"].endswith(", natural standby, automount-only")
                and row["mount_context_unchanged"] is True
                and row["zero_block_io_wakes_and_smart_attempts"] is True
                and row["zero_nfs_rpc_and_procedures"] is True
                and 299900000000 <= lo <= hi <= 300100000000):
            raise ValueError("incompatible interval for " + name)
        user, nice, system, idle, wait, irq, softirq, steal = row["system_ticks"]
        if any(t < 0 for t in row["system_ticks"]) or row["tasks"] < 0:
            raise ValueError("regressing counter")
        busy = user + nice + system + irq + softirq
        ticks = busy + idle + wait + steal
        if not ticks:
            raise ValueError("no elapsed ticks")
        if i < 3:
            baseline = p4_input["p012"][i]
            if (baseline["busy_ticks"] != busy or baseline["all_ticks"] != ticks
                    or any(row[k] != baseline[k] for k in baseline if k not in ("busy_ticks", "all_ticks"))):
                raise ValueError("changed reference in " + name)
        pct, rate = 100 * busy / ticks, row["tasks"] / 300
        observations.append(dict(profile=name, source=row["sha256"], manifest=row["manifest_sha256"],
                                 busy=busy, ticks=ticks, cpu_pct=pct, tasks=row["tasks"], tasks_s=rate,
                                 probes=row["natural_power_probes_delta"], duration_ns=[lo, hi],
                                 error_pp=pct-expected["busy_pct"][i],
                                 error_tasks_s=rate-expected["tasks_s"][i]))

    def contrasts(field):
        a, b, c, d = (r[field] for r in observations)
        return dict(p1_p0=b-a, p2_p0=c-a, p3_p1=d-b, p3_p2=d-c, p3_p0=d-a,
                    interaction=(d-b)-(c-a))

    return dict(observations=observations, cpu_pp=contrasts("cpu_pct"), tasks=contrasts("tasks"),
                fit_allowed=False, scored=False)


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    paths = [folder / "observations.json", folder.parent / "web-storage-v1/forecast.json",
             folder.parent / "idle-phase-v1/p4-input.json"]
    print(json.dumps(compare(*(json.loads(p.read_bytes()) for p in paths)), indent=2))
