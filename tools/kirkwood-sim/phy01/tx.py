# SPDX-License-Identifier: GPL-3.0-or-later
"""One flow per guarded TX window. Public projection without network identities."""
import json
from hashlib import sha256
from pathlib import Path
from .transfer import read, PRIOR, PUBLIC


def require(ok, label):
    if not ok:
        raise ValueError(label)


def project(raw, peer, irq=None):
    """Call only for admitted transfers with the enclosing guardian checked."""
    p = json.loads(raw)
    require(p["status"]=="complete" and not p["unconfirmed"],"partial")
    r = p["result"]
    require(r["source"]=="ge0" and r["target"]==peer and peer in ("ryzen","i3"),"path")
    require(r["MiB"]==32 and r["rate_MiB_s"]==4 and not r["fit_allowed"],"dose")
    require(all(r[k] is True for k in ("integrity","rate_match","generator_headroom","receiver_headroom")),"status")
    require(irq is None or (type(irq) is int and irq>0),"port IRQ")
    row = dict(peer=peer, raw_sha256=sha256(raw).hexdigest(), irq=irq)
    for role in ("tx","rx"):
        a = p["details"][role]
        b = r[role]
        require(a["verified"] and a["role"]==role and a["MiB"]==32,"integrity")
        require(a["before"]["tcp"]["snd_mss"]==a["after"]["tcp"]["snd_mss"]==1448
                if role=="tx" else True,"MSS")
        t = b["tcp"]
        for field in ("segs_in","total_retrans","data_segs_out","data_segs_in",
                      "bytes_retrans","bytes_acked","bytes_received","bytes_sent"):
            require(type(t[field]) is int and t[field]>=0 and
                    a["after"]["tcp"][field]-a["before"]["tcp"][field]==t[field],field)
        require(b["tick_delta"]==[x-y for x,y in zip(a["after"]["ticks"],a["before"]["ticks"],strict=True)],"ticks")
        require(b["cpu_ns"]==a["cpu_ns"] and b["hz"]==100,"clock")
        row[role] = {k:b[k] for k in ("body_MiB_s","cpu_ns","hz","tick_delta","max_block_gap_ns","max_lag_ns",
                                       "drain_ns","active_ns","nic","tcp","global_delta","tick_span_ns")}
    return row


def score(row):
    forecast = read(PUBLIC/"prior.json",PRIOR)["tx"]
    tx,rx = row["tx"],row["rx"]
    t,u = tx["tcp"],rx["tcp"]
    require(t["bytes_acked"]==u["bytes_received"]==32*2**20,"content")
    require(t["bytes_sent"]==t["bytes_acked"]+t["bytes_retrans"],"retransmit account")
    ticks=tx["tick_delta"]
    require(len(ticks)==8 and min(ticks)>=0 and sum(ticks)>0,"cpu")
    active=sum(ticks)-ticks[3]-ticks[4]
    worker=tx["cpu_ns"]/32e6
    residue=rx["nic"]["rx_packets"]-u["segs_in"]
    s=t["data_segs_out"]-u["data_segs_in"]
    originals=t["data_segs_out"]-t["total_retrans"]
    err=originals-forecast["original_data_segments"]
    irq=row["irq"]
    irq_err=None if irq is None else irq/forecast["port_irq"]-1
    return dict(peer=row["peer"],sender_busy_pct=active*100/sum(ticks),
        sender_gross_ms_per_MiB=active*1000/(tx["hz"]*32),worker_ms_per_MiB=worker,
        worker_error_ms_per_MiB=worker-forecast["worker_ms_per_MiB"],
        receiver_ms_per_MiB=rx["cpu_ns"]/32e6, R=residue,S=s,
        retrans_per_MiB=t["total_retrans"]/32,retrans_per_segment=t["total_retrans"]/t["data_segs_out"],
        originals_estimate=originals,segment_error=err,segment_pass=abs(err)<=forecast["segment_tolerance"],
        irq_relative_error=irq_err,irq_pass=None if irq is None else abs(irq_err)<=forecast["irq_relative_tolerance"],
        historical_band="other receiver" if row["peer"]!="ryzen" else
            ("low" if 19<=residue<=431 else "high" if 858<=residue<=5332 else "outside"))


if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pair",type=Path)
    parser.add_argument("peer",choices=("ryzen","i3"))
    parser.add_argument("--irq",type=int)
    args=parser.parse_args()
    row=project(args.pair.read_bytes(),args.peer,args.irq)
    print(json.dumps(dict(window=row,score=score(row)),sort_keys=True,indent=2))
