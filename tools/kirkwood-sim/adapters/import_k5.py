"""Read one immutable K5 batch from Git objects, verify it, project physical windows."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

from adapters.k5_exchange import load, ratios, ref
from dataset import Campaign, audit
from dataset.k5 import hash_file
from dataset.rules import check, digest

BASE="docs/evidence/v1.91-rc1/k5-exchange"


def project(c,m,w,origin):
    """Preserve distinct acquisition windows and all unaligned intervals in provenance."""
    check(m["source_kind"]=="physical","physical projection only")
    duration=w["end_ns"]-w["start_ns"] if None not in (w["start_ns"],w["end_ns"]) else None
    scenario=dict(family_id="k5-bench",workload=m["profile"],arrival_model="observed_aggregate",
                  duration_ns=duration,hardware_revision="88F6282",topology={"controllers":m["controllers"]},
                  offered_load={"nfs_offer_Bps":w["nfs_offer_Bps"]})
    config=dict(kernel_sha=m["build_sha"],dtb_sha=m["dtb_sha"],driver_stage=m["config_id"],
                instrumentation=m["diagnostic"],md_profile=w["md_state"],cesa_profile=w["provider"],
                **{k:w[k] for k in ("rx_usec","tx_usec","rx_budget","tx_credit","refill_credit")})
    provenance=dict(source=origin,window=w["window_id"],run=w["run_id"],pair=w["pair_id"],
                    clocks=m["clock"],times={k:w[k] for k in ("start_ns","end_ns","counter_start_ns",
                        "counter_end_ns","useful_ns","coverage_ns")},read_actual_bytes=w["read_actual_bytes"],
                    read_max_bytes=w["read_max_bytes"],source_digest=digest(w))
    run=dict(source_kind="physical",session_id=w["session_id"],replica=w["replica"],status=w["status"],
             stop_reason=w["stop_reason"],split="validation",coverage_ns=w["coverage_ns"],
             formula_version="k5-batch-1",assumptions=provenance)
    fields=("smb_bytes","nfs_bytes","cpu_ns","softirq_ns","polls","mac_frames","tx_descriptors",
            "rx_processed","refill_success")
    raw={("counter_"+k if k in ("cpu_ns","softirq_ns") else k):w[k]
         for k in fields if w[k] is not None}
    raw.update({"irq_"+k:v for k,v in (w["irq"] or {}).items() if v is not None})
    metrics={k:w[k] for k in ("smb_max_pause_ns",) if w[k] is not None}
    den,counts,flags,missing={},{},[],dict(w["missing_reason"])
    ratio=ratios(w,m)
    if ratio is not None:
        den.update(useful_bytes=w["smb_bytes"]+w["nfs_bytes"])
        metrics.update(cpu_ns=w["cpu_ns"],cpu_ms_MiB=ratio)
    else:
        missing["cpu_ms_MiB"]="intervals, coverage, positive bytes or integrity unavailable"
    method=w.get("percentile_method")
    if w["dashboard_count"] is not None:
        counts["dashboard"]=w["dashboard_count"]
        if method:
            metrics.update({k:w[k] for k in ("dashboard_p95_ns","dashboard_p99_ns") if w[k] is not None})
        elif w["dashboard_count"]:
            missing["dashboard_method"]="retain in source only"
    aligned=duration and duration==w["coverage_ns"]
    if not aligned:
        missing["interval"]="absent or partial acquisition, see source bounds"
    if duration!=w["coverage_ns"]:
        flags.append("partial_coverage")
    window=dict(window_id=w["window_id"],start_ns=0 if aligned else None,end_ns=duration if aligned else None,
                metrics=metrics,raw_deltas=raw,sample_counts=counts,denominators=den,
                missing_reasons=missing,percentile_method=method,flags=flags)
    useful=None
    if w["integrity"] is True and None not in (w["smb_bytes"],w["nfs_bytes"]):
        useful=w["smb_bytes"]+w["nfs_bytes"]
    outcome=dict(integrity=w["integrity"],useful_bytes=useful,cpu_ns=metrics.get("cpu_ns"),
                 censored=True if w["status"]!="success" else w.get("censored"))
    return c.add(scenario,config,run,[window],[outcome])


def report(path,revision):
    manifest,data=load(path)
    c=Campaign()
    origin=dict(git_sha=revision,batch_id=manifest["batch_id"],manifest_sha256=hash_file(path/"manifest.json"))
    links=[]
    if manifest["source_kind"]=="physical":
        for w in data["windows"]:
            rid=project(c,manifest,w,origin)
            links.append(dict(ref=ref(w),run_id=rid,cpu_ms_MiB=ratios(w,manifest)))
        audit(c.data)
    return dict(**origin,source_kind=manifest["source_kind"],counts={k:len(v) for k,v in data.items()},
                status=dict(Counter(w["status"] for w in data["windows"])),
                tcp_unknown_or_replaced=sum(t["continuous"] is not True for t in data["tcp"]),
                projected=links,local_decisions=len(c.data["decisions"]))


def from_git(revision,batch,repo):
    check(re.fullmatch(r"[a-f0-9]{40}",revision) and re.fullmatch(r"[a-zA-Z0-9_.-]+",batch)
          and batch not in (".",".."),"full SHA and batch name")
    tree=f"{revision}:{BASE}/{batch}"
    def git(*args):
        return subprocess.check_output(["git","-C",repo,*args])
    names=set(git("ls-tree","--full-tree","--name-only",tree).decode().splitlines())
    check({"manifest.json","windows.jsonl","tcp.jsonl"}<=names,"incomplete package")
    check({n for n in names if n.endswith(".jsonl")}<={"windows.jsonl","tcp.jsonl","poll.jsonl"},
          "unknown stream")
    with TemporaryDirectory() as tmp:
        path=Path(tmp)
        for name in sorted(names & {"manifest.json","windows.jsonl","tcp.jsonl","poll.jsonl"}):
            (path/name).write_bytes(git("show",tree+"/"+name))
        summary=report(path,revision)
        check(summary["batch_id"]==batch,"wrong batch")
        return summary


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("revision")
    cli.add_argument("batch")
    cli.add_argument("--repo",type=Path,default=Path.cwd())
    args=cli.parse_args()
    print(json.dumps(from_git(args.revision,args.batch,args.repo),indent=2,sort_keys=True))
