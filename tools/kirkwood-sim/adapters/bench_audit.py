"""Reconcile previously validated, ordered K5 sessions and separate wire observations."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess

from adapters.holdout import read
from adapters.k5_snapshots import separate, snapshot
from dataset.rules import check, decode, unique

WIRE="ae2b47e6cb6abc49f2306351bc0dcc47e77dab10"
PATH="docs/evidence/v1.91-rc1/smb-server-data/k5-physical/threshold-wire.json"


def geometry(records):
    caps=unique((r["read_cap_bytes"],r) for r in records)
    check(sorted(caps)==[96*1024,120*1024,128*1024],"unexpected READ series")
    for cap,r in sorted(caps.items()):
        check(r["direction"]=="nas-to-client" and r["single_read_geometry_matches"]
              and r["provider_actual"] is None and r["provider_missing_reason"],"unexpected source")
        check(r["verified_bytes"]==16*1024**2 and r["transform_overhead_bytes"]==52,"wire scope")
        full,tail=divmod(r["verified_bytes"],cap)
        message=cap+80
        histogram={str(message):full}
        if tail:
            histogram[str(tail+80)]=1
        check(histogram==r["message_bytes_histogram"],"unexpected message histogram")
        # A hypothetical stream96 subdivision applies only above the historical threshold.
        chunks,remainder=divmod(message,96*1024) if message>131072 else (None,None)
        yield dict(read_bytes=cap,full_messages=full,message_bytes=message,
                   file_tail_bytes=tail,tail_message_bytes=tail+80 if tail else None,
                   modeled_stream96_full_chunks=chunks,modeled_stream96_tail_bytes=remainder,
                   provider_observed=None)


def counters(w):
    """Preserve comparable raw deltas. No normalisation across Ethernet, NAS and client bounds."""
    record={k:w[k] for k in ("run_id","window_id","status","stop_reason")}
    if w["status"]!="success":
        return record
    record.update(eth_ns=w["eth_last_uptime_ns"]-w["eth_first_uptime_ns"],
                  eth_irq_30=w["irq"]["30"],nas_ns=w["counter_end_ns"]-w["counter_start_ns"],
                  cesa_irq_37=w["irq"]["37"],pcie_7042_irq_35=w["irq"]["35"],
                  read_max_bytes=w["read_max_bytes"],nfs_offer_Bps=w["nfs_offer_Bps"],
                  initial_cold=w["initial"]["cold_start"],storage=[])
    for before,after in zip(w["before"]["storage"],w["after"]["storage"],strict=True):
        device={k:before[k] for k in ("controller_id","scope","port")}
        for name in ("read_sectors","write_sectors"):
            lo,hi=before[name],after[name]
            device[name]=hi-lo if None not in (lo,hi) and hi>=lo else None
        record["storage"].append(device)
    return record


def audit(packages,repo):
    raw=subprocess.check_output(["git","-C",repo,"show",WIRE+":"+PATH])
    report=dict(wire_git_sha=WIRE,wire_sha256=sha256(raw).hexdigest(),
                geometry=list(geometry(decode(raw))),sessions=[])
    prior=[]
    identity=None
    for spec in packages:
        revision,batch=spec.split(":",1)
        summary,m,rows=read(revision,batch,repo)
        check(m["source_kind"]=="physical" and m["fit_allowed"] is False
              and m["snapshot_version"]==1 and m["profile"]==batch,"physical snapshots only")
        key=[m[k] for k in ("device_id","clock","clocksource","dtb_sha","build_sha","controllers")]
        if identity is None:
            identity=key
        check(key==identity,"device or clocks changed")
        separate(rows,prior)
        for w in rows:
            check((batch=="rx-01")==(w.get("application_protocol")=="ssh"),"protocol")
            snapshot(w)
        prior.extend(rows)
        report["sessions"].append(dict(
            git_sha=revision,batch=batch,manifest_sha256=summary["manifest_sha256"],
            source={k:m[k] for k in ("samba_sha","ethernet_sha","runner_sha256") if k in m},
            sessions=sorted({w["session_id"] for w in rows}),counts=summary["counts"],status=summary["status"],
            tcp_replaced_or_unknown=summary["tcp_unknown_or_replaced"],
            records=[counters(w) for w in rows],
            checked_snapshots=sum(w["status"]=="success" for w in rows),
            missing_app_bounds=sum(None in (w["start_ns"],w["end_ns"]) for w in rows)))
    report["distinct_records"]=len(prior)
    report["successful_windows"]=sum(w["status"]=="success" for w in prior)
    return report


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("packages",nargs="+",help="SHA:batch in acquisition order, one revision per session")
    cli.add_argument("--repo",type=Path,default=Path.cwd())
    args=cli.parse_args()
    print(json.dumps(audit(args.packages,args.repo),indent=2,sort_keys=True))
