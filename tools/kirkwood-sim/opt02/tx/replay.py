"""OPT-02 TX. Independent evidence check + ideal fluid sensitivity only."""
import hashlib
import json
import sys
from pathlib import Path

PIN = "59f4a832bb27a9042e57762107e0333028024cae797bb4a1f919b8b8b47d75d1"
LINE = 125_000_000  # wire byte equivalents / s
RESERVE = 1536  # hypothesis, 6 x 256


def evidence(path):
    raw = Path(path).read_bytes()
    if hashlib.sha256(raw).hexdigest() != PIN:
        raise ValueError("unexpected ETH-06 input")
    d = json.loads(raw)
    w = d["windows"][1]
    t = w["bank"]["totals"]
    if (d["fit_allowed"], w["alias"], w["status"]) != (False, "eth06-t0-85-val-r2", "complete"):
        raise ValueError("wrong window")
    if t["tx_desc"] != t["descriptors"] or t["descriptors"] != sum(
            t[k] for k in ("coherent_reclaim", "map_tso_ok", "map_head_ok", "map_frag_ok")):
        raise ValueError("descriptor mismatch")
    keep = "xmit tso segments descriptors coherent_reclaim map_tso_ok map_head_ok map_frag_ok kicks peak stops busy"
    return dict(sha256=PIN, alias=w["alias"], fit_allowed=False,
                bank={k: t[k] for k in keep.split()}, metrics=w["metrics"])


def model(clock, mbps, burst_kib, alpha):
    token = min(1023, (mbps*1000*64)//(clock//1000))
    rate = token*clock/512  # nominal charge bytes / s
    bucket = min(65535, (burst_kib*1024+255)//256)*256
    usable = max(0, bucket-RESERVE)
    cost = max(0, alpha-rate/LINE)
    def extra(kib, initial):
        x = kib*1024
        return round(max(0, (alpha*x-initial)/rate-x/LINE)*1e6, 3)
    return dict(tclk_Hz=clock, requested_Mbps=mbps, token=token,
                nominal_Mbps=round(8*rate/1e6, 6), requested_KiB=burst_kib,
                bucket_B=bucket, charge_fraction=round(alpha, 8),
                uninterrupted_full_start_KiB=round(usable/cost/1024, 3) if cost else None,
                full_extra_us={k: extra(k, usable) for k in (64, 256, 512)},
                empty_extra_us_256=extra(256, 0),
                gap_to_restore_64_us=round(min(cost*65536, usable)/rate*1e6, 3))


if __name__ == "__main__":
    rows = [model(c, m, b, a) for c in (200000000, 166666667)
            for m in (800, 900, 950, 1000)
            for b in (16, 32, 64, 16384) for a in (1, 1514/1538)]
    assert model(200000000, 1000, 16384, 1)["bucket_B"] == 16776960
    assert model(200000000, 1000, 16, 1)["full_extra_us"][512] == 0
    assert model(200000000, 900, 16, 1)["uninterrupted_full_start_KiB"] == 145
    assert model(200000000, 900, 32, 1)["full_extra_us"][256] == 0
    print(json.dumps(dict(observed=evidence(sys.argv[1]), hypothetical_fluid=rows),
                     sort_keys=True, indent=2))
