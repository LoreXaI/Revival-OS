"""Offline r3 pilot. Default output is CSV. --extract emits relative times only."""
import argparse
import csv
import json
from pathlib import Path
import sys

DATA = Path(__file__).resolve().parents[1] / "smb-server-data"
MIB = 2**20


def check(ok, label):
    if not ok:
        raise ValueError(label)


def extract(path, arms):
    # diagnose.py: absolute deadline shared by the two client tasks.
    # smb_measure.observe: duration ends exactly at deadline on bench_cutoff.
    raw = {p["name"]: p for p in map(json.loads, path.read_text().splitlines())}
    times = {}
    for name in "DUH":
        p, arm = raw[name], arms[name]
        smb = p["smb"]
        check(p["stats"] == arm["stats"] and p["seconds"] == arm["seconds"], name)
        check(smb["status"] == "bench_cutoff" and all(
            smb[k] == v for k, v in arm["smb"].items()), name)
        check(p["before"]["port"] == p["after"]["port"] == 1445, name)
        origin = p["start"] + p["seconds"] - smb["duration_s"]
        check(smb["started_at"] <= origin <= smb["returned_at"], name)
        points = p["nfs"]["progress"]
        check(p["nfs"]["verified"] and all(
            start <= end and n == i*MIB for i, (start, end, n) in enumerate(points, 1)
        ), name)
        times[name] = [round((end-origin)*1e6) for _, end, _ in points]
    return times


def overlap(arm, times):
    points = arm["smb"]["progress"]
    a, b = max(zip(points, points[1:]), key=lambda pair: pair[1][0]-pair[0][0])
    lo, hi = round(a[0]*1e6), round(b[0]*1e6)
    check(len(times) == arm["nfs"]["verified_reads"] == arm["nfs_bytes"]/MIB
          and times == sorted(times) and 0 < times[0] <= times[-1] <= 25e6, arm["name"])
    inside = [t for t in times if lo < t <= hi]
    edges = [lo, *inside, hi]
    return dict(start_s=lo/1e6, end_s=hi/1e6, gap_s=(hi-lo)/1e6,
                nfs_in_gap_MiB=len(inside), nfs_gap_MiB_s=len(inside)*1e6/(hi-lo),
                nfs_inner_MiB=sum(lo+100000 < t <= hi-100000 for t in inside),
                max_empty_ms=max(y-x for x, y in zip(edges, edges[1:]))/1000)


def row(arm, times):
    s = arm["stats"]
    t, window = s["interval_s"], arm["seconds"]
    smb, nfs = arm["smb_bytes"]/MIB, arm["nfs_bytes"]/MIB
    useful = smb+nfs
    cpu = s["cpu_ms"]
    busy = sum(cpu[k] for k in ("user", "nice", "system", "irq", "softirq"))
    check(arm["status"] == "observed" and window == 25 and t > window
          and busy == s["busy_ms"] and arm["before"]["clk_tck"] == arm["after"]["clk_tck"] == 100
          and all(arm[k]["sync_action"] == "idle" for k in ("before","after")), arm["name"])
    d = dict(case=arm["name"], interval_s=t, smb_MiB_s=smb/window, nfs_MiB_s=nfs/window,
             irq_eth_s=s["irq"]["eth"]/t, soft_net_events_s=s["softirq"]["eth"]/t,
             soft_all_ms_s=cpu["softirq"]/t, retrans_s=s["tcp_retrans"]/t,
             direct_pages_s=s["vm"]["pgscan_direct"]/t,
             kswapd_pages_s=s["vm"]["pgscan_kswapd"]/t, ctxt_s=s["ctxt"]/t,
             busy_ms_MiB=busy/useful, soft_all_ms_MiB=cpu["softirq"]/useful,
             irq_eth_MiB=s["irq"]["eth"]/useful, nfs_server_MiB=s["nfs"]["read_bytes"]/MIB,
             nfs_client_MiB=nfs)
    if times:
        d.update(overlap(arm, times))
    return {k:round(v, 6) if isinstance(v, float) else v for k,v in d.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--extract", type=Path, metavar="PHASES_JSONL")
    args = parser.parse_args()
    pilot = json.loads((DATA/"physical-idle-controls.json").read_text())["runs"][1]
    arms = {a["name"]: a for a in pilot["arms"]}
    check("".join(arms) == "SNDUHCI" and len(pilot["arms"]) == 7, "pilot")
    if args.extract:
        print(json.dumps(extract(args.extract, arms)))
        return
    times = json.loads((DATA/"kernel-nfs-end-us.json").read_text())
    check(set(times) == set("DUH"), "times")
    rows = [row(a, times.get(k)) for k, a in arms.items()]
    writer = csv.DictWriter(sys.stdout, fieldnames=rows[2].keys(), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)


if __name__ == "__main__":
    main()
