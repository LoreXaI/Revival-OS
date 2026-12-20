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
                first_progress_s=row["smb_first_progress_ns"]/1e9 if row["smb_first_progress_ns"] is not None else None,
                pause_s=row["smb_max_pause_ns"]/1e9, dashboard_n=row["dashboard_count"],
                dashboard_p95_s=row["dashboard_p95_ns"]/1e9 if row["dashboard_p95_ns"] else None,
                busy_pct=row["counter_busy_ns"]/(ticks*1e5),
                irq_per_total_mib=row["eth_delta"]["irq"]/(smb+nfs) if smb+nfs else None,
                polls_per_total_mib=row["polls"]/(smb+nfs) if smb+nfs else None)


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


def screen(reference, rows):
    """Fixed margins in raw window units. Strict comparisons precede rounding."""
    first, last = reference[0], reference[-1]
    e.require(first["stage"]=="opening" and last["stage"]=="closing" and
              all(r["status"]=="success" and r["useful_ns"]==60*10**9 and r["dashboard_p95_ns"] is not None
                  for r in (first,last)), "invalid P0 reference")
    floors = dict(smb_bytes=8*e.MIB, nfs_bytes=6*e.MIB, dashboard_p95_ns=400_000_000)
    margins = {k:max(abs(last[k]-first[k]),v) for k,v in floors.items()}
    paired = {}
    for r in rows:
        if r["status"]=="success":
            e.require(r["stage"]=="copies" and r["useful_ns"]==60*10**9, "P2 timed window")
            paired.setdefault(r["pair_id"], {})[r["tx_profile"]] = r
    results = []
    for key, pair in paired.items():
        if set(pair) != {"stock","stream32"}:
            continue
        a,b = pair["stock"], pair["stream32"]
        delta = subtract({k:b[k] for k in floors},{k:a[k] for k in floors})
        p95 = delta["dashboard_p95_ns"]
        results.append(dict(pair_id=key,delta=delta,smb_gain=delta["smb_bytes"]>margins["smb_bytes"],
                            nfs_loss=delta["nfs_bytes"] < -margins["nfs_bytes"],
                            dashboard_increase=None if p95 is None else p95>margins["dashboard_p95_ns"]))
    return dict(margins=margins,seconds=60,pairs=results)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--screen", action="store_true")
    args = parser.parse_args()
    folder = args.folder
    rows = e.validate(folder)
    e.require(e.read(folder/"manifest.json")["timing_eligible"], "timed campaign only")
    if args.screen:
        e.require(rows[0]["session_id"].startswith("p2-copy-"), "P2 screening only")
        sys.stdout.buffer.write(e.encode(screen(e.validate(e.HERE/"sim06"/"p0-reference-01"),rows)))
        return
    output = summary(rows)
    writer = csv.DictWriter(sys.stdout, output[0].keys(), delimiter="\t", lineterminator="\n")
    writer.writeheader()
    for data in output:
        writer.writerow({k:f"{v:.6f}" if isinstance(v,float) else v for k,v in data.items()})


if __name__ == "__main__":
    main()
