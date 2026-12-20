# SPDX-License-Identifier: GPL-3.0-or-later
"""Recompute the historic s12 worker, CPU and fault comparison from signed-off snapshots."""
import csv
import hashlib
import json
import math
from pathlib import Path
import statistics
import subprocess

BASE = Path(__file__).resolve().parents[3] / "docs/evidence/v1.91-rc1"
REV = "389ded37b221669903200be7f369efce8482325c"
BATCH = "docs/evidence/v1.91-rc1/k5-exchange/cesa-matched-01"
MIB = 1 << 20


def require(condition):
    if not condition:
        raise ValueError("s12 coverage or aggregate mismatch")


def source(filename):
    return subprocess.check_output(["git", "show", f"{REV}:{BATCH}/{filename}"], cwd=BASE)


def delta(a, b, field):
    d = b[field] - a[field]
    require(d >= 0)
    return d


def audit_row(w, t):
    c = w["cesa_trial"]
    worker = c["worker"]
    a, b = worker["first"], worker["last"]
    require(w["session_id"] == "s12" and w["status"] == "success" and w["integrity"] is True)
    require(w["replica"] == int(t["replica"]) and c["sequence"] == int(t["sequence"]))
    require(w["provider"] == t["provider"] and c["arm"] == t["arm"])
    require(w["read_max_bytes"] == 122880 and w["nfs_offer_Bps"] == 8*MIB)
    require(w["smb_bytes"] == w["smb_verified_bytes"] == 48*MIB)
    require(w["nfs_bytes"] == w["nfs_verified_bytes"])
    require(c["schedule_met"] and len(c["actions"]) == 3)
    for act, seconds in zip(c["actions"], [2, 22, 42]):
        require(act["planned_ns"] == w["start_ns"] + seconds*10**9)
        require(act["digest_match"] and act["local_bytes"] == 16*MIB)
        require(act["read_lengths"] == {"122880": 136, "65536": 1})
    require(worker["same_tree_worker"] and a["clk_tck"] == b["clk_tck"] == 100)
    require(a["reply_ns"] <= w["start_ns"] < w["start_ns"] + w["useful_ns"] <= b["send_ns"])
    user, system = (delta(a, b, k) for k in ("user", "system"))
    cpu_ms = 1000*(user + system)/a["clk_tck"]
    require(cpu_ms*10**6 == w["worker_cpu_ns"] == worker["worker_cpu_ns"])
    minor = delta(a, b, "minflt")
    major = delta(a, b, "majflt")
    require(minor == worker["minor_faults"] and major == worker["major_faults"] == 0)
    first, last = w["before"], w["after"]
    require(first["clk_tck"] == last["clk_tck"] == 100)
    dt = [(x["uptime_ns"] + x["uptime_end_ns"])//2 for x in (first, last)]
    require(dt == [w["counter_start_ns"], w["counter_end_ns"]])
    ticks = [y-x for x, y in zip(first["cpu_ticks"], last["cpu_ticks"], strict=True)]
    require(min(ticks[:8]) >= 0)
    busy = 10*sum(ticks[k] for k in (0, 1, 2, 5, 6))
    require(busy*10**6 == w["counter_busy_ns"])
    span = (dt[1]-dt[0])/10**9
    values = dict(worker_user_ticks=user, worker_system_ticks=system, worker_tick_hz=a["clk_tck"],
                  worker_cpu_ms=cpu_ms, worker_ms_per_smb_mib=cpu_ms/48,
                  worker_minor_faults=minor, worker_major_faults=major,
                  worker_first_rss_kib=a["rss_kib"], worker_last_rss_kib=b["rss_kib"],
                  smb_useful_bytes=w["smb_bytes"], nfs_useful_bytes=w["nfs_bytes"],
                  get_slots=len(c["actions"]), system_sample_s=span, system_idle_ms=ticks[3]*10,
                  system_softirq_ms=ticks[6]*10, system_busy_pct=10*busy/sum(ticks[:8]), system_busy_ms=busy,
                  irq_cesa=delta(first["irq"], last["irq"], "37"),
                  get_max_active_pause_us=max(a["max_active_sink_gap_us"] for a in c["actions"]),
                  max_flush_delay_ns=max(a["flushed_ns"]-a["planned_ns"] for a in c["actions"]))
    for field, value in values.items():
        if not math.isclose(value, float(t[field]), abs_tol=0.000001):
            raise ValueError((field, value, t[field]))
    return values


def main():
    manifest = json.loads(source("manifest.json"))
    raw = source("windows.jsonl")
    require(manifest["fit_allowed"] is False)
    require(hashlib.sha256(raw).hexdigest() == manifest["file_hashes"]["windows.jsonl"])
    with (BASE / "smb-server-data/k5-cesa/matched-01.tsv").open() as fo:
        table = list(csv.DictReader(fo, delimiter="\t"))
    require(len(table) == 6)
    arms = {"software": [], "afalg": []}
    for line, t in zip(raw.splitlines(), table, strict=True):
        arms[t["arm"]].append(audit_row(json.loads(line), t))
    for arm, rows in arms.items():
        require(len(rows) == 3)
        print(arm, "worker_ms_per_smb_mib", statistics.median(r["worker_ms_per_smb_mib"] for r in rows),
              "minor_faults", [r["worker_minor_faults"] for r in rows])


if __name__ == "__main__":
    main()
