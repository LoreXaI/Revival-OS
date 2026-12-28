# SPDX-License-Identifier: GPL-3.0-or-later
"""PHY-01: independent cross-check of the incomplete SMB sequence on firmware 96."""
import csv
import json
from pathlib import Path
import sys
from .smb import replay, ZERO, MIB
from .transfer import read
from .tx import require

LOT = "phy01-smb96-abba-01-r3"
PIN = "731335276c852196a80e5945d036e4ecbd22561d968dc8a29062e74b67b268fa"
REVIEW = "d1194451848894fc2ff0c0f4a9a48973773c5ab93dee5550e7461b2969e3336e"


def project(base):
    root = base/LOT
    data = replay(root, PIN)
    other = read(base/"smb96-r3-review.json", REVIEW)["arms"]
    require(data["paired"] is None and data["stop"]["slot"]=="a2" and
            [r["slot"] for r in data["rows"]]==["a8","b1","b2"],"unexpected series")
    edges = {}
    for key in ["a8","b1","b2","a2"]:
        folder = root/(LOT+"-"+key)
        def get(name):
            return json.loads((folder/(name+".json")).read_bytes())
        report = get("result")
        before,after = (get(k+"-standby-edge") for k in ("before","after"))
        require(all(report[k] is True for k in ("preflight_verified","cleanup_verified",
                "postflight_verified","listener-cleanup_witness")) and
                get("cleanup")==dict(remaining=[],verified=True) and
                all(get("listener-cleanup")[k] for k in ("listener_reaped","verified","auth_absent"))
                and other[key]["remote_release_verified"],"custody")
        require(before["raid_io"]==after["raid_io"] and all(
            e["md_state"]=="idle" and e["protection"]["current"] and
            e["protection"]["mode"]=="normal" and not any(any(f.values()) for f in e["flags"])
            and len(e["members"])==2 and all(m["input_power"]==m["power"]=="standby"
            and m["health"]=="good" for m in e["members"]) for e in (before,after)) and
            all(a["stats"]==b["stats"] and a["wakes"]==b["wakes"]
                for a,b in zip(before["members"],after["members"])), "disk edges")
        edges[key]=dict(released=True, standby_edges=True, counters_unchanged=True,
                        publication_delta_s=after["publication_s"]-before["publication_s"])
        if key!="a2":
            row, = (r for r in data["rows"] if r["slot"]==key)
            peer = other[key]
            require(peer["eligible"] and peer["depth"]==row["peak_reads"] and
                    peer["MiB_s"]==row["MiB_s"] and peer["gap_ms"]==row["max_gap_ns"]/1e6
                    and peer["nas_ticks"]==row["system_wider"]["cpu_delta"] and
                    sum(peer["worker_ticks"])*10==row["worker"]["worker_ms"],"independent review")
        else:
            veto=get("transport")["events"]["health"]["samples"][-1]["storage_veto"]
            require(veto==other[key]["veto"] and not other[key]["eligible"] and
                    other[key]["diagnostic_integrity"]==dict(bytes=49*MIB,sha256=ZERO),
                    "independent veto")
            with (folder/"get-prefix.csv").open() as stream:
                last=list(csv.DictReader(stream))[-1]
            require(last["event"]=="end" and int(last["result"])==49*MIB and
                    int(last["status"])==0,"diagnostic dose")
            edges[key].update(eligible=False,diagnostic_bytes=49*MIB,integrity_by_B=ZERO,
                              first=veto["first"],sequence=veto["sequence"],markers=veto["markers"],
                              same_generation=veto["generation_before"]==veto["generation_after"])
    a,b,_=data["rows"]
    ratio=b["MiB_s"]/a["MiB_s"]
    return dict(review_sha256=REVIEW,manifest_sha256=PIN,fit_allowed=False,edges=edges,
                descriptive_first_pair=dict(slots=["a8","b1"],ratio=ratio,rate_pass=ratio>=.95,
                earlier=b["first_ns"]<a["first_ns"],max_relative=b["max_gap_ns"]/a["max_gap_ns"]-1,
                duration_delta_ns=b["app_ns"]-a["app_ns"],no_long_gap=b["count_ge_500ms"]==0),
                complete_contrast=None)


if __name__=="__main__":
    print(json.dumps(project(Path(sys.argv[1]).resolve()),indent=2,sort_keys=True))
