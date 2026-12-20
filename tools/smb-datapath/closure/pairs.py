# SPDX-License-Identifier: GPL-3.0-or-later
"""Report matched differences and reliability without pooling loads or diagnostics."""
import argparse
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median
import sys
import plan
import reduce as r

CONFIRM = "closure-cs-free-confirm"
FLOORS = {key:plan.MARGINS[name] for key, name in (
    ("smb_bytes", "smb_bytes_per_window"), ("nfs_bytes", "nfs_bytes_per_window"),
    ("dashboard_p95_ns", "dashboard_p95_ns"), ("smb_max_pause_ns", "file_pause_ns"))}


def metrics(row):
    smb, nfs = row["smb_bytes"], row["nfs_bytes"]
    total = smb + nfs
    return dict({k:row[k] for k in FLOORS}, total_bytes=total, smb_share=smb/total,
                smb_mib_s=smb/(60*plan.MIB), nfs_mib_s=nfs/(60*plan.MIB),
                total_mib_s=total/(60*plan.MIB), counter_busy_ns=row["counter_busy_ns"],
                idle_ns=row["idle_ns"], first_progress_ns=row.get("smb_first_progress_ns"),
                dashboard_errors=row["dashboard_errors"])


def usable(row):
    return row["status"] == "success" and row["integrity"] is True and row["useful_ns"] == 60*10**9


def subtract(lhs, rhs):
    return {k:lhs[k]-rhs[k] if None not in (lhs[k], rhs[k]) else None for k in lhs}


def summarize(rows):
    batch = rows[0]["session_id"]
    members = defaultdict(list)
    for row in rows:
        p = row["closure"]["plan"]
        if p["pair"]:
            members[row["pair_id"]].append(row)
    first, last = rows[0], rows[-1]
    margins = drift = None
    if (first["stage"], last["stage"]) == ("opening", "closing") and usable(first) and usable(last):
        drift = subtract(metrics(last), metrics(first))
        margins = {k:max(abs(drift[k]), floor) if drift[k] is not None else None for k, floor in FLOORS.items()}

    pairs = []
    for key, pair in members.items():
        p = pair[0]["closure"]["plan"]
        order = "".join(row["closure"]["plan"]["arm"] for row in pair)
        item = dict(pair_id=key, comparison=p["comparison"], order=order, observed=p["observed"],
                    status=[row["status"] for row in pair], delta=None, above_margin=None)
        pairs.append(item)
        if len(pair) != 2 or not all(map(usable, pair)):
            continue
        a, b = (pair[order.index(arm)] for arm in p["comparison"].split("-"))
        if p["stage"] == "fixed":
            def fixed(row):
                return dict(worker_cpu_ns=row["worker_cpu_ns"], worker_minor=row["worker"]["minflt"],
                            worker_major=row["worker"]["majflt"], nfs_bytes=row["nfs_bytes"],
                            active_get_ns=sum(g["get_duration_ns"] for g in row["gets"]),
                            pause_ns=row["smb_max_pause_ns"], idle_ns=row["idle_ns"],
                            counter_busy_ns=row["counter_busy_ns"], dashboard_p95_ns=row["dashboard_p95_ns"])
            item["fixed_delta"] = subtract(fixed(a), fixed(b))
            continue
        if p["observed"]:
            def memory(row):
                return dict(group_rss_kib=row["closure"]["sampled_group_max_rss_kib"],
                            child_rss_kib=row["child_group"]["child_max_observed_rss_kib"],
                            child_minor=row["child_group"]["child_minor_faults"])
            item["diagnostic_delta"] = subtract(memory(a), memory(b))
            continue
        d = item["delta"] = subtract(metrics(a), metrics(b))
        if margins is not None:
            item["above_margin"] = {k:None if None in (d[k], v) else int(d[k]>v)-int(d[k]<-v)
                                    for k, v in margins.items()}
    return dict(batch_id=batch, load={0:"solo", None:"free", 8*plan.MIB:"limit"}[first["nfs_offer_Bps"]],
                attempts=Counter(row["status"] for row in rows), unstarted=len(r.plans()[batch])-len(rows),
                drift=drift, margins=margins, pairs=pairs)


def report(blocks):
    sessions = []
    grouped = defaultdict(list)
    for rows in blocks:
        data = summarize(rows)
        batch = data["batch_id"]
        r.require(all(s["batch_id"] != batch for s in sessions), "duplicate batch")
        sessions.append(data)
        for pair in data["pairs"]:
            if pair["delta"] is None:
                continue
            for order in (pair["order"], "all"):
                # Always retain the supplementary block by name. Even wildcard
                # CLI input must leave the preregistered primary aggregates unchanged.
                for session in ((batch,) if batch == CONFIRM else (batch, "all")):
                    grouped[(data["load"],pair["comparison"],order,session)].append(pair["delta"])
    stats = []
    for (load, comparison, order, session), deltas in sorted(grouped.items()):
        table = {}
        for k in deltas[0]:
            values = [d[k] for d in deltas if d[k] is not None]
            if values:
                table[k] = dict(n=len(values), low=min(values), median=median(values), high=max(values))
        stats.append(dict(load=load, comparison=comparison, order=order, session=session, metrics=table))
    result = dict(sessions=sessions, paired=stats)
    if any(s["batch_id"] == CONFIRM for s in sessions):
        result["excluded_from_pooled"] = [CONFIRM]
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folders", type=Path, nargs="+")
    sys.stdout.buffer.write(r.encode(report(map(r.load, parser.parse_args().folders))))
