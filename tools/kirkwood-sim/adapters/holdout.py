"""Frozen K4 reference applied to external K5 controls. No model selection or training."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
import subprocess

from adapters.k5_snapshots import separate, snapshot, supersession
from adapters.import_k5 import BASE, from_git
from adapters.physical import observations
from adapters.physical.calibrate import fit, BY_FRAME, METRICS
from dataset.k5 import tsv
from dataset.rules import decode, check, unique

PAUSE="6c405bb087850471627ec7fdb0860542c143d473"
MANIFEST="5038bbda0fc1ddacdae31d0ecf72754b1b2feab356b8d9bb0b06fff7cd68d09b"
BUILD="2df1393de4a8df2577603eecf9d02db97e45f8dbcae77aec8c599623cce6ed9b"
NOTES="7c25219c0186714a822db6d9b274cd7888ac63595f4d834e90472f2fcb5678e9"
LIMITS=(8388608,262144)


def read(revision,batch,repo):
    summary=from_git(revision,batch,repo)
    def blob(name):
        return subprocess.check_output(["git","-C",repo,"show",f"{revision}:{BASE}/{batch}/{name}"])
    manifest=decode(blob("manifest.json"))
    buf=blob("windows.jsonl")
    check(sha256(buf).hexdigest()==manifest["file_hashes"]["windows.jsonl"],"data integrity")
    return summary, manifest, [decode(line) for line in buf.splitlines()]


def inputs(revision,batch,repo):
    summary,m,rows=read(revision,batch,repo)
    check(m["source_kind"]=="physical" and m["config_id"]=="c2" and m["build_sha"]==NOTES,
          "outside the frozen image")
    check(m["diagnostic"]=="c0-base" and m["profile"]==batch,"unexpected probe or profile")
    if batch=="pause-01":
        check(revision==PAUSE and summary["manifest_sha256"]==MANIFEST,"wrong pause control")
        summary["usage"]="retrospective"
    else:
        check(batch in ("pause-02","validation-01"),"outside the protocol")
        control,reference,prior=read(PAUSE,"pause-01",repo)
        check(control["manifest_sha256"]==MANIFEST,"wrong pause control")
        for field in ("dtb_sha","device_id","clock","clocksource","guard_version","controllers","build_source"):
            check(m[field]==reference[field],"different "+field)
        check(m["fit_allowed"] is False and m["snapshot_version"]==1,"snapshot contract")
        for w in rows:
            snapshot(w)
        summary.update(runner_sha256=m["runner_sha256"],samba_sha=m["samba_sha"],
                       cold_start=[w["run_id"] for w in rows if w["initial"]["cold_start"] is True],
                       warm_verified=[w["run_id"] for w in rows if w["initial"]["warm_verified"] is True],
                       snapshots_checked=sum(w["status"]=="success" for w in rows))
        if batch=="pause-02":
            check(m["superseded_git_sha"]==PAUSE and m["supersedes"]=="pause-01","unknown predecessor")
            check(m["file_hashes"]["tcp.jsonl"]==reference["file_hashes"]["tcp.jsonl"],"different TCP")
            supersession(prior,rows)
            summary.update(usage="retrospective",supersedes="pause-01",new_windows=0)
        else:
            check(m["runner_sha256"]=="385e6992809360cf0baa6ccb1cc362e591700e56e594c24b975a8f876b5a8fc3",
                  "review runner change before validation")
            check(m["validation_only"] is True and
                  m["model_freeze_sha"]=="85fcc996e4d66e0a69399f6d064ca707acbd8c66" and
                  m["validation_protocol_sha"]=="1c57c802b7aef9337de46d08c19802807d19fdae","freeze")
            check({w["session_id"] for w in rows}=={"s3"},"expected prospective session s3")
            separate(rows,prior)
            summary["usage"]="prospective"
    return summary,rows


def domain(w):
    if w["status"]!="success" or w["integrity"] is not True:
        return w["status"] if w["status"]!="success" else "integrity"
    if (w["rx_usec"],w["tx_usec"],w["rx_budget"],w["tx_credit"],w["refill_credit"],
            w["md_state"])!=(250,0,64,64,64,"idle"):
        return "configuration"
    if w["read_max_bytes"] not in LIMITS or w["read_actual_bytes"]!=w["read_max_bytes"]:
        return "READ"
    if w.get("negotiated_read_bytes")!=w["read_max_bytes"]:
        return "negotiation"
    if w["useful_ns"]!=60_000_000_000 or w["coverage_ns"]!=w["useful_ns"]:
        return "duration"
    if w["nfs_offer_Bps"]==8388608:
        return "8"
    if w["nfs_offer_Bps"] is None and w["missing_reason"].get("nfs_offer_Bps")=="uncapped":
        return "free"
    return "NFS"


def actual(w):
    seconds=w["useful_ns"]/1e9
    first,last=w["counter_start_ns"],w["counter_end_ns"]
    a,b=w.get("eth_first_uptime_ns"),w.get("eth_last_uptime_ns")
    eth=None if None in (a,b) or b<=a else (b-a)/1e9
    counter=None if None in (first,last) or last<=first else (last-first)/1e9
    rate=lambda n,s:n/s if n is not None and s else None
    smb,nfs=rate(w["smb_bytes"],seconds),rate(w["nfs_bytes"],seconds)
    # The frame-conditioned softirq reference requires coextensive endpoints.
    busy=rate(w["softirq_ns"],counter) if (a,b)==(first,last) else None
    return dict(irq_eth_per_s=rate((w["irq"] or {}).get("30"),eth),
                poll_per_s=rate(w["polls"],eth),softirq_fraction=None if busy is None else busy/1e9,
                smb_Bps=smb,nfs_Bps=nfs,total_frames_per_s=rate(w["mac_frames"],eth),
                throughput_Bps=None if None in (smb,nfs) else smb+nfs,
                smb_pause_ns=w["smb_max_pause_ns"],dashboard_p95_ns=w["dashboard_p95_ns"],
                dashboard_p99_ns=w["dashboard_p99_ns"])


def scores(rows):
    model=fit(observations())
    grouped=defaultdict(list)
    for w in rows:
        cohort=domain(w)
        if cohort not in ("8","free"):
            continue
        measured=actual(w)
        for metric in METRICS:
            if metric.startswith("dashboard_") and w.get("percentile_method")!="nearest_rank":
                continue
            value=measured[metric]
            scale=measured["total_frames_per_s"] if metric in BY_FRAME else 1
            if value is None or scale is None:
                continue
            pred=model["SMB-encrypted+NFS-"+cohort,BUILD,metric]*scale
            grouped[cohort,metric].append(((w["session_id"],w["pair_id"],w["replica"]),w["read_max_bytes"],value,pred))
    for (cohort,metric),points in sorted(grouped.items()):
        index=unique(((pid,size),(v,p)) for pid,size,v,p in points)
        pair_ids=sorted({pid for pid,_ in index if all((pid,size) in index for size in LIMITS)})
        diffs=[tuple(b-a for a,b in zip(index[pid,LIMITS[0]],index[pid,LIMITS[1]]))
               for pid in pair_ids]
        for size in LIMITS:
            samples=[(v,p) for _,s,v,p in points if s==size]
            if not samples:
                continue
            obs,pred=zip(*samples)
            errors=[abs(v-p) for v,p in samples]
            relative=[abs(v-p)/v for v,p in samples if v>0]
            yield dict(nfs=cohort,metric=metric,read_bytes=size,n=len(obs),
                       observed_min=min(obs),observed_median=median(obs),observed_max=max(obs),
                       predicted_median=median(pred),mae=sum(errors)/len(errors),
                       mape_pct=100*sum(relative)/len(relative) if relative else None,n_relative=len(relative),
                       complete_pairs=len(diffs),opposite=sum(a*b<0 for a,b in diffs),
                       predicted_ties=sum(b==0 for a,b in diffs),observed_ties=sum(a==0 for a,b in diffs),
                       delta_256k_minus_8m_min=min((a for a,b in diffs),default=None),
                       delta_256k_minus_8m_max=max((a for a,b in diffs),default=None))


def evaluate(revision,batch,repo,dest):
    summary,rows=inputs(revision,batch,repo)
    summary.update(no_joint_ethernet_cpu_bounds=sum((w.get("eth_first_uptime_ns"),w.get("eth_last_uptime_ns"))
             !=(w["counter_start_ns"],w["counter_end_ns"]) for w in rows),
             domain_counts=dict(Counter(map(domain,rows))),predictor="K4 train MAC only",
                   split="external",new_fit=False,
                   smb_post_cutoff_bytes=sum(w.get("smb_post_cutoff_bytes") or 0 for w in rows),
                   dashboard_samples=sum(w["dashboard_count"] or 0 for w in rows))
    values=list(scores(rows))
    table=tsv(values) if values else b""
    summary["scores_sha256"]=sha256(table).hexdigest()
    dest.mkdir(parents=True,exist_ok=False)
    (dest/"scores.tsv").write_bytes(table)
    (dest/"import.json").write_text(json.dumps(summary,indent=2,sort_keys=True)+"\n")


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("revision")
    cli.add_argument("batch")
    cli.add_argument("dest",type=Path)
    cli.add_argument("--repo",type=Path,default=Path.cwd())
    args=cli.parse_args()
    evaluate(args.revision,args.batch,args.repo,args.dest)
