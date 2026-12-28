# SPDX-License-Identifier: GPL-3.0-or-later
"""Test whether two disjoint physical sequences fit one future joint observation.
No device access. No prediction of actual concurrent rates or eligibility.
"""
import json
from pathlib import Path
from .inverse import BATCH
from .monitor96 import require
from .smb import INVERSE_GATE
from .transfer import read

SOLO = "64b4d4ee0208acbb3140aecacf90b36c80b67763c2b0fc75573862974b0dd871"


def project(first_to_post_ns, app_ns):
    require(type(app_ns) is int and 0 < app_ns <= first_to_post_ns, "application clocks")
    return {str(n): (first_to_post_ns + (n-1)*app_ns)/1e9 for n in (1, 2, 3, 5)}


def budget(physical, extracts):
    batch = physical / "phy01-r2-smb96-baab-01"
    idx = read(batch/"manifest.json", BATCH)
    gate = read(batch/"gate.json", INVERSE_GATE)["plan"]
    rows = read(extracts/"report.json","f9dc0243ae73373d56ba45f0f71a5b5f8dd4b003ba970e23df388473029717db")["inverse"]
    solo = read(extracts/"solo.json","b8f265fee7103bf78e585ea73bbbc729373098d94e9ab846031d8cd17aaeec11")
    require(rows["source_sha256"]==BATCH and solo["manifest_sha256"]==SOLO and
            solo["primary_metrics_complete"], "separate arms")
    limits = {key:gate[key] for key in ("application_end_s", "reader_deadline_s",
                                        "reader_lease_s", "listener_lease_s")}
    series = []
    for row in rows["rows"]:
        if row["cap_B"] != 1048576:
            continue
        path = batch.name+"-"+row["slot"]+"/guard-clocks.json"
        clocks = read(batch/path, idx[path])
        require(clocks["clock"]=="host-monotonic-ns" and clocks["verified"],"reader")
        roles = clocks["roles"]
        first = min(x["first_ns"] for x in roles.values())
        post = max(x["post_send_ns"] for x in roles.values())
        end = max(x["complete_ns"] for x in roles.values())
        require(first < post <= end, "post")
        series.append(dict(slot=row["slot"], input_sha256=idx[path], first_to_complete_s=(end-first)/1e9,
                           app_s=row["app_ns"]/1e9, seconds_to_post_send=project(post-first,row["app_ns"])))
    require([r["slot"] for r in series]==["b1","b2"],"one-MiB pair")
    marks = solo["elapsed_from_armed_ms"]
    to_ready = (marks["READY"]-marks["GO"])/1000
    sample = (marks["STOP"]-marks["READY"])/1000
    drain = (marks["RELEASE"]-marks["STOP"])/1000
    return dict(schema="phy01-mixed-feasibility-1", md_manifest=SOLO, smb_manifest=BATCH,
                smb_limits=limits, single_session_projection=series,
                md_seconds=dict(to_ready=to_ready, one_phase=sample, drain=drain,
                                three_equal_to_stop=to_ready+3*sample,
                                three_equal_with_drain=to_ready+3*sample+drain,
                                decision_deadline=210),
                scope="Arithmetic only. Three equal protected windows assume identical costs and no transitions. Repeated GETs add only isolated app times. No common observation.")


if __name__=="__main__":
    import sys
    print(json.dumps(budget(Path(sys.argv[1]), Path(sys.argv[2])), sort_keys=True, indent=2))
