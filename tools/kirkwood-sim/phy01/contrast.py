# SPDX-License-Identifier: GPL-3.0-or-later
"""Original score and explanatory decomposition of IRQ, with no parameter update."""
import json
from hashlib import sha256
from pathlib import Path
from statistics import median,mean
import sys
from .transfer import read,PUBLIC,PRIOR
from .windows import verify, require


def historical():
    return read(PUBLIC.parents[1]/"eth06/repeats-v1/blocks.json",
        "cfdde01607542340cacc4f2cb79e497035afc1b083230436b8dd4cf158400cac")


def recover(root):
    rows=[]
    for group in historical():
        folder=root/("eth06-f1-repeats-b%02d"%group["block"])
        manifest=read(folder/"manifest.json",group["manifest_sha256"])
        path,=[f for f in manifest if f.endswith("pair.json") and "-tx-c/" in f]
        r=read(folder/path,manifest[path])["result"]
        t=r["tx"]["tcp"]
        require(r["MiB"]==32 and r["rate_MiB_s"]==4 and r["integrity"] and r["source"]=="ge0","historic")
        rows.append(dict(block=group["block"],pair_sha256=manifest[path],
                         reverse=t["segs_in"],reverse_bytes=t["bytes_received"],
                         original=t["data_segs_out"]-t["total_retrans"]))
    return rows


def compare(history,groups):
    offsets=[]
    for group,extra in zip(historical(),history,strict=True):
        w,=[w for w in group["windows"] if w["direction"]=="TX" and w["arm"]=="C"]
        t,=w["flows"]
        require(extra["block"]==group["block"] and extra["reverse_bytes"]==0 and
                extra["original"]==t["data_segs_out"]-t["total_retrans"],"historical accounting")
        offsets.append(w["ge0_irq"]-extra["reverse"])
    ref=read(PUBLIC/"prior.json",PRIOR)["tx"]
    cases=[]
    for group in groups:
        verify(group)
        for row in group['rows']:
            peer=row['peer']
            outcome=row['score']
            observed=row["irq"]
            reverse=row['tx']['tcp']['segs_in']
            require(not row['tx']['tcp']['bytes_received'] and observed,"profile")
            cases.append(dict(peer=peer,irq=observed,reverse=reverse,
                irq_minus_reverse=observed-reverse,
                ratio=outcome["originals_estimate"]/reverse,
                forecast_APE_pct=abs(ref["port_irq"]/observed-1)*100,
                diagnostic_APE_pct=abs((reverse+median(offsets))/observed-1)*100,
                segment_error=outcome["segment_error"],
                abs_worker_error_ms_per_MiB=abs(outcome['worker_error_ms_per_MiB'])))
    require([x['peer'] for x in cases]==['ryzen','i3','i3','ryzen'],"order")
    metrics=("forecast_APE_pct","diagnostic_APE_pct","abs_worker_error_ms_per_MiB")
    return dict(schema="phy01-abba-1",fit_allowed=False,reference=history,
        historical_irq_minus_reverse=offsets,cases=cases,
        mean={k:mean(x[k] for x in cases) for k in metrics},
        caveat="Diagnostic uses measured reverse traffic after exposure. Different clocks for NIC IRQ and socket. Not an independent forecast or causal attribution.")


if __name__=="__main__":
    groups=[json.loads((PUBLIC/f"off0{i}.json").read_bytes()) for i in (1,2)]
    if len(sys.argv)>1:
        print(json.dumps(compare(recover(Path(sys.argv[1])),groups),indent=2,sort_keys=True))
    else:
        saved=json.loads((PUBLIC/"contrast.json").read_bytes())
        require(compare(saved["reference"],groups)==saved,"mismatch")
        print("PASS PHY-01 4 archived, 4 contemporary, 2 orders")
