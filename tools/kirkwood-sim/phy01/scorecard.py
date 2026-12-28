# SPDX-License-Identifier: GPL-3.0-or-later
"""Re-evaluate the independent observations from the three public extracts."""
import json
from statistics import mean
from .transfer import PRIOR, PUBLIC, read
from .igb import describe
from .windows import verify
from .smb import derived
from .tx import require


def summary():
    cfg=read(PUBLIC/"prior.json",PRIOR)
    def get(n,stem):
        return json.loads((PUBLIC.parent/f"v{n}"/(stem+".json")).read_bytes())
    tx=[]
    for part in ("off01","off02"):
        block=get(1,part)
        verify(block)
        tx.extend(block["rows"])
    smb=get(2,"smb")
    require(smb["prior"]==PRIOR and smb["details"]==derived(smb["rows"]) and
            smb["stop"]["slot"]=="a2" and smb["paired"] is None,"SMB incomplete")
    a,b,_=smb["rows"]
    ab=get(2,"closure")["descriptive_first_pair"]
    require(ab["ratio"]==b["MiB_s"]/a["MiB_s"] and
            ab["rate_pass"]==(ab["ratio"]>=.95) and ab["max_relative"]==b["max_gap_ns"]/a["max_gap_ns"]-1
            and ab["earlier"]==(b["first_ns"]<a["first_ns"]) and
            ab["no_long_gap"]==(b["count_ge_500ms"]==0),"first contrast")
    clock,igb=get(3,"clock"),get(3,"igb")
    meta=igb["instrument"]
    count=meta["counters"]
    require(clock["prior_sha256"]==PRIOR and not clock["historical"] and
            clock["block_sha256"]==igb["source_sha256"] and clock["capture_sha256"]==meta["raw_sha256"]
            and meta["drops"]==meta["invalid"]==count["lost"]==0 and count["rx"]+count["tx"]==count["seen"]
            and clock["session_sha256"]==igb["rows"][1]["manifest_sha256"] and
            igb["perturbation"]==describe(igb["rows"]),"coverage")
    fixed=clock["fixed"]
    g=cfg["clock"]
    total=sum(r["n16"] for r in clock["reads"])
    exact=sum(r["exact16"] for r in clock["reads"])
    require(total==fixed["size"]["16"] and exact==fixed["exact_ack"]["16"] and
            sum(r["groups"] for r in clock["reads"])==fixed["groups"] and
            fixed["full_16_periods"]>=g["min_groups_of_16"] and
            clock["cluster_ns"]==g["cluster_ns"],"group accounting")
    lo,hi=g["median_period_us"]
    predicates=dict(exact_ack=exact/total>=g["exact_ack_min_fraction"],
                    mode=[int(n) for n,v in fixed["size"].items() if v==max(fixed["size"].values())]==[g["group_mode"]],
                    period=lo*1000<=fixed["full_16_median_ns"]<=hi*1000)
    require(fixed["predicates"]==predicates,"prior score")
    by_peer={}
    for peer in ("ryzen","i3"):
        subset=[r for r in tx if r["peer"]==peer]
        by_peer[peer]=dict(windows=len(subset),irq_pass=sum(r["score"]["irq_pass"] for r in subset),
            segment_pass=sum(r["score"]["segment_pass"] for r in subset),
            irq_MAPE_pct=mean(abs(cfg["tx"]["port_irq"]/r["irq"]-1)*100 for r in subset),
            worker_MAE_ms_per_MiB=mean(abs(r["score"]["worker_error_ms_per_MiB"]) for r in subset))
    worst=max(igb["receiver"]["delivery"],key=lambda w:w["gap_ns"])
    require(worst["gap_ns"]==igb["rows"][1]["max_gap_ns"],"longest read")
    return dict(schema="phy01-scorecard-v1",prior=PRIOR,fit_allowed=False,
                calibration_changed=False,held_out_boot_used=False,isolated_tx=by_peer,
                smb_first_contrast_only=ab,balanced_result=None,clock_one_GET=predicates,
                coverage_exact16=[exact,total],wait_share_of_max=worst["until_data_ns"]/worst["gap_ns"],
                missing=dict(raid="no active physical check",nfs="no comparable overlap",
                  allocation="layout only",storage="reader and guest only",saturation="no physical sweep",
                  B2="no new mass episode",direct="management path unavailable"))


if __name__=="__main__":
    print(json.dumps(summary(),indent=2,sort_keys=True))
