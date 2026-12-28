# SPDX-License-Identifier: GPL-3.0-or-later
"""Reproduce the two paired scores from the public second-turn evidence."""
from hashlib import sha256
import json
from .inverse import BATCH, PREFLIGHT
from .resume import HISTORY, forecast
from .smb import contrast, derived, require, read, RESUME

ROOT = HISTORY / "resume-v1"


def score():
    freeze = read(ROOT/"freeze.json", RESUME)
    require(freeze == forecast(), "freeze")
    ref = read(HISTORY/"transfer-v1/report.json",freeze["inputs"]["phy01/transfer-v1/report.json"])
    base, = [x for x in ref["smb_sensitivity"] if not x["wait_us_per_read"] and not x["worker_us_per_read"]]
    require(not ref["fit_allowed"] and not ref["profile_changed"], "legacy profile")
    report = json.loads((ROOT/"report.json").read_bytes())
    block = report["inverse"]
    require(report["baseline"]["preflight_sha256"] == PREFLIGHT and block["prior"] == RESUME
            and block["source_sha256"] == BATCH and block["stop"] is None, "identity")
    rows = block["rows"]
    pairs = contrast(rows, inverse=True)
    require(pairs == block["paired"] and block["details"] == json.loads(json.dumps(derived(rows))), "reduction")
    discrepancies = []
    for r,t in zip(rows,report["transport"],strict=True):
        tx,rx = t["tcp"]["nas"],t["tcp"]["pc"]
        require(t["slot"] == r["slot"] and t["wire_bytes"] == rx["bytes_received"] ==
                sum(b*n for b,n in t["frame_sizes"]), "bytes")
        require(tx["data_segs_out"]-rx["data_segs_in"] == t["gap_segments"] and
                tx["bytes_retrans"] == t["mss"]*tx["total_retrans"] and
                t["segments_by_frames"] == sum(n*((b+t["mss"]-1)//t["mss"])
                                                for b,n in t["frame_sizes"]), "accounting")
        model = base["one" if r["cap_B"] == 2**20 else "eight"]
        errors = {k: (model[k+"_us"]*1000-observed)/1e6 for k,observed in (
            ("duration",r["app_ns"]),("worker",r["worker"]["worker_ms"]*1000000),
            ("first",r["first_ns"]),("max_gap",r["max_gap_ns"]))}
        discrepancies.append(dict(slot=t["slot"], pred_minus_observed_ms=errors,
            predicted_segments_minus_received=t["segments_by_frames"]-rx["data_segs_in"],
            tx_minus_rx_minus_retrans=t["gap_segments"]-tx["total_retrans"]))
    return dict(schema="phy01-rescore-1", fit=False, physical_sessions=1,
                report_sha256=sha256((ROOT/"report.json").read_bytes()).hexdigest(),
                scope="One RAM QD1 boot. Model replay without retuning. TCP frame segmentation conditioned on measured frames.",
                errors=discrepancies, reference_ratio=base["rate_ratio"],
                reference_minus_observed_pp=[(base["rate_ratio"]-p["ratio"])*100 for p in pairs],
                matched_contrasts={k:[p[k] for p in pairs] for k in ("earlier","max_lower","no_long_gap","rate_pass")},
                all_pass=all(p[k] for p in pairs for k in ("earlier","max_lower","no_long_gap","rate_pass")))


if __name__=="__main__":
    print(json.dumps(score(),sort_keys=True,indent=2))
