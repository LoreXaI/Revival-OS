"""Validate explicit K6 telemetry. Never translate IRQ totals into provider or poll timing."""
from collections import Counter
import argparse
from pathlib import Path
import re
from .common import blob,code_id,decode,digest,require,stream,write

KEY=("session","run","sample")
UNITS={"time":"ns","sizes":"B","irq":"events","cpu":"ns"}
FAMILIES={"cesa","eth-t0"}
OPTIONAL={
    "cesa":("worker_user_ns","worker_system_ns","system_busy_ns","irq_cesa","smb_bytes",
            "nfs_bytes","max_pause_ns","initial_ns","last_ns","cpu_start_ns","cpu_end_ns",
            "digest_ok","fallback_reason","data_pdus","control_pdus","socket_continuous","tcp_bytes"),
    "eth-t0":("entry_ns","last_main_ns","complete_ns","completed","rearm_ns","exit_ns",
              "tx_desc","rx_processed","refill_attempts","refill_success","irq_overlap_ns",
              "mmio_visible_ns","line_ns","lost","clock_cost_ns","off_ns","on_ns")
}


def nat(x):
    return type(x) is int and x>=0


def validate(row,family):
    require(all(re.fullmatch(r"[a-zA-Z0-9_-]{1,48}",row[k]) for k in KEY),"identifier")
    fields=OPTIONAL[family]
    extra={"demand","requested","fallback","software_verified"} if family=="cesa" else {"clock"}
    require(set(row)==set(KEY)|set(fields)|extra|{"missing_reason"},"fields")
    missing={k for k in fields if row[k] is None}
    require(set(row["missing_reason"])==missing and all(row["missing_reason"].values()),"missing reason")
    for k in fields:
        if row[k] is None or k in ("data_pdus","fallback_reason"):
            continue
        if k in ("digest_ok","completed","socket_continuous"):
            require(type(row[k]) is bool,k)
        else:
            require(nat(row[k]),k)
    return cesa(row) if family=="cesa" else poll(row)


def cesa(row):
    require(row["demand"] in ("equal_work","free","preflight"),"demand")
    require(row["requested"] in ("software","afalg","default"),"mode")
    require(type(row["software_verified"]) is bool,"software attestation")
    require(nat(row["fallback"]),"fallback count")
    require(not row["fallback"] or row["fallback_reason"],"fallback without cause")
    require(row["socket_continuous"] is True or row["tcp_bytes"] is None,"replaced TCP socket")
    providers=set()
    for pdu in row["data_pdus"] or []:
        require(set(pdu)=={"provider","payload_bytes","ccm_bytes","count"},"PDU fields")
        require(all(nat(pdu[k]) and pdu[k]>0 for k in ("payload_bytes","ccm_bytes","count")),"PDU counts")
        require(pdu["ccm_bytes"]>=pdu["payload_bytes"],"message shorter than payload")
        require(pdu["provider"] in ("nettle","cesa","unknown"),"provider")
        providers.add(pdu["provider"])
    if not providers or "unknown" in providers:
        attribution="unknown"
    elif len(providers)>1:
        attribution="mixed"
    elif providers=={"nettle"} and row["requested"]=="software" and row["software_verified"]:
        attribution="forced_software_verified"
    else:
        attribution="confirmed_"+next(iter(providers))
    a,b,c,d=(row[k] for k in ("initial_ns","last_ns","cpu_start_ns","cpu_end_ns"))
    for left,right in ((a,b),(c,d)):
        require(None in (left,right) or left<right,"time order")
    busy=row["system_busy_ns"]
    require(None in (c,d,busy) or busy<=d-c,"single core")
    common=(a,b)==(c,d) and None not in (a,b,busy,row["smb_bytes"],row["nfs_bytes"])
    eligible=common and row["digest_ok"] is True and row["demand"]=="equal_work"
    total=row["smb_bytes"]+row["nfs_bytes"] if eligible else None
    return dict(provider=attribution,system_ms_MiB=busy*1048576/1e6/total if total else None,
                reason=None if total else "need equal-work coverage, verified positive bytes and common bounds")


def poll(row):
    require(row["clock"],"clock")
    stamps=[row[k] for k in ("entry_ns","last_main_ns","complete_ns","rearm_ns","exit_ns") if row[k] is not None]
    require(stamps==sorted(stamps),"poll order")
    a,b=row["entry_ns"],row["exit_ns"]
    if None not in (a,b,row["irq_overlap_ns"]):
        require(row["irq_overlap_ns"]<=b-a,"IRQ overlap")
    if None not in (row["refill_success"],row["refill_attempts"]):
        require(row["refill_success"]<=row["refill_attempts"],"refill count")
    for x,y in (("rearm_ns","mmio_visible_ns"),("mmio_visible_ns","line_ns")):
        require(None in (row[x],row[y]) or row[x]<=row[y],"visibility order")
    complete=None not in (a,row["last_main_ns"],row["rearm_ns"],b)
    return dict(software_gap_ns=row["rearm_ns"]-row["last_main_ns"] if complete else None,
                reason=None if complete else "incomplete software timeline or no rearm")


def reduce(rows,family):
    require(family in FAMILIES,"family")
    seen={}
    stats=dict(accepted=0,rejected=0,duplicates=0,missing=Counter(),errors=Counter())
    accepted=[]
    for index,row in enumerate(rows,1):
        try:
            derived=validate(row,family)
            key=tuple(row[k] for k in KEY)
            if key in seen:
                require(seen[key]==row,"conflicting duplicate")
                stats["duplicates"]+=1
                continue
            seen[key]=row
        except (ValueError,TypeError,KeyError) as exc:
            stats["rejected"]+=1
            stats["errors"][str(exc)]+=1
            continue
        stats["accepted"]+=1
        stats["missing"].update(row["missing_reason"].keys())
        accepted.append(dict(record=index,raw=row,derived=derived))
    return stats,accepted


def verify(meta,raw):
    require(meta["schema"]=="k6-telemetry-v1" and meta["units"]==UNITS,"contract")
    require(meta["family"] in FAMILIES and meta["kind"] in ("physical","simulated"),"kind")
    require(meta["data_sha256"]==digest(raw),"digest")
    for field in ("build_sha256","library_sha256") if meta["family"]=="cesa" else ("build_sha256",):
        require(re.fullmatch("[a-f0-9]{64}",meta[field]),"identity")
    return reduce([decode(x) for x in raw.splitlines()],meta["family"])


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("revision")
    cli.add_argument("path")
    cli.add_argument("manifest_sha256")
    cli.add_argument("dest",type=Path)
    args=cli.parse_args()
    buf=blob(args.revision,args.path+"/manifest.json")
    require(digest(buf)==args.manifest_sha256,"wrong manifest")
    meta=decode(buf)
    stats,rows=verify(meta,blob(args.revision,args.path+"/records.jsonl"))
    args.dest.mkdir(parents=True,exist_ok=False)
    result=stream(args.dest/"records.jsonl",rows)
    write(args.dest/"manifest.json",dict(source=meta,revision=args.revision,path=args.path,
          manifest_sha256=args.manifest_sha256,counts=stats,output=result,code=code_id("telemetry.py")))
