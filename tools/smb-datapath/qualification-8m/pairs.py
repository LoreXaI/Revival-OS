# SPDX-License-Identifier: GPL-3.0-or-later
"""Report timed observations per window and signed pair differences. No pooling."""
import argparse
import csv
import statistics
import sys
from pathlib import Path
import exchange as e


def metrics(row):
    seconds = row["useful_ns"]/1e9
    smb = row["smb_bytes"]/e.MIB
    nfs = row["nfs_bytes"]/e.MIB
    ticks = sum(row["after"]["cpu_ticks"]) - sum(row["before"]["cpu_ticks"])
    return dict(smb_mib_s=smb/seconds, nfs_mib_s=nfs/seconds, total_mib_s=(smb+nfs)/seconds,
                first_progress_s=row["smb_first_progress_ns"]/1e9,
                pause_s=row["smb_max_pause_ns"]/1e9, dashboard_n=row["dashboard_count"],
                dashboard_p95_s=row["dashboard_p95_ns"]/1e9 if row["dashboard_p95_ns"] else None,
                busy_pct=row["counter_busy_ns"]/(ticks*1e5),
                irq_per_total_mib=row["eth_delta"]["irq"]/(smb+nfs),
                polls_per_total_mib=row["polls"]/(smb+nfs))


def subtract(lhs, rhs):
    return {k: lhs[k]-rhs[k] if lhs[k] is not None and rhs[k] is not None else None for k in lhs}


def summary(rows):
    results, pairs = [], {}
    for row in rows:
        if row["status"] == "interrupted":
            results.append(dict(kind="window", key=row["run_id"], status="interrupted",
                                arm=row["tx_profile"] if row["tx_profile"] != "r4" else row["provider_requested"]))
            continue
        mode = row["tx_profile"] if row["stage"] == "copies" else row["provider_requested"]
        data = metrics(row)
        results.append(dict(kind="window", key=row["run_id"], status=row["status"], arm=mode, **data))
        if row["stage"] in ("comparison", "copies") and row["status"] == "success":
            pairs.setdefault(row["pair_id"], {})[mode] = data
    if rows[0].get("stage") == "opening" and all(r["status"]=="success" for r in (rows[0],rows[-1])):
        results.append(dict(kind="drift", key="closing-opening", status="success", arm="afalg",
                            **subtract(metrics(rows[-1]), metrics(rows[0]))))

    differences = []
    for key, pair in pairs.items():
        if len(pair) != 2:
            continue
        a,b = ("stock","stream32") if "stock" in pair else ("software","afalg")
        delta = subtract(pair[b], pair[a])
        results.append(dict(kind="pair", key=key, status="success", arm=f"{b}-{a}", **delta))
        differences.append(delta)
    if differences:
        for fn in (min, statistics.median, max):
            stat = {}
            for field in differences[0]:
                values = [r[field] for r in differences]
                stat[field] = None if None in values else fn(values)
            results.append(dict(kind=fn.__name__, key=len(differences), status="success", arm=f"{b}-{a}", **stat))
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    folder = parser.parse_args().folder
    rows = e.validate(folder)
    e.require(e.read(folder/"manifest.json")["timing_eligible"], "timed campaign only")
    output = summary(rows)
    writer = csv.DictWriter(sys.stdout, output[0].keys(), delimiter="\t", lineterminator="\n")
    writer.writeheader()
    for data in output:
        writer.writerow({k:f"{v:.6f}" if isinstance(v,float) else v for k,v in data.items()})


if __name__ == "__main__":
    main()
