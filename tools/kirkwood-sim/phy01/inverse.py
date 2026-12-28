# SPDX-License-Identifier: GPL-3.0-or-later
"""Second independent order. Interval accounting, never a packet chronology."""
from collections import Counter
import json
from pathlib import Path
import sys
from .smb import RESUME, read, replay, require
from .resume import forecast

BATCH = "5220fb80dd6fd99f63913a8df51ad3379cbf4855e22516e0caeec87dbef20404"
PREFLIGHT = "2ef3fb3d792bce6adcc2dac681ea08afd9b8ef075a78739431d75ba6ed5d762b"
NOTES = {"md_note":"e2596268d2cb9911c125c72182c0b9fe8adc410ea15e6b3b598b8712a3b33fc7",
         "raid1_note":"adc0974d95db17f59903122c0f5aed2d2328762b9f1d8af08cfe4dbe2bd6fb82"}


def baseline(path):
    p = read(path, PREFLIGHT)
    v = p["values"]
    require(p["rc"] == 0 and p["matches_install"] == dict(boot=True, notes=True, fdt=True)
            and all(v[k] == h for k,h in NOTES.items()), "installed image")
    counts = Counter((t["name"], t["nice"], t["policy"]) for t in p["threads"])
    return dict(preflight_sha256=PREFLIGHT, script_sha256=p["script_sha256"],
                observed=[dict(role=r,nice=n,policy=s,threads=c) for (r,n,s),c in sorted(counts.items())],
                services=p["services"], raid_job=p["maintenance"]["jobs"]["raid-check"],
                values={k:x for k,x in v.items() if k not in ("boot","uptime_begin","uptime_end")},
                scope="Published health and selected tasks only. No disk wake or per-thread I/O priority measurement.")


def segment_count(frames, lo, hi, mss):
    """One ceiling per complete frame. This intentionally ignores TCP packing."""
    cursor = estimate = 0
    sizes = Counter()
    require(0 <= lo < hi and mss > 0, "span")
    for pos,kind,length,*_ in frames:
        require(pos == cursor and kind in ("plain","transform") and length > 0, "framing")
        n = length + (56 if kind == "transform" else 4)
        cursor += n
        if pos >= hi or cursor <= lo:
            continue
        require(lo <= pos and cursor <= hi, "partial frame")
        sizes[n] += 1
        estimate += (n + mss - 1)//mss
    require(sum(k*v for k,v in sizes.items()) == hi-lo, "coverage")
    return dict(wire_bytes=hi-lo, frame_sizes=sorted(sizes.items()), segments_by_frames=estimate)


def transport(root, row):
    folder = root/row["id"]
    inner = read(folder/"manifest.json",row["manifest_sha256"])
    samples = read(folder/"endpoint-pair.json",inner["endpoint-pair.json"])["rows"]
    frames = read(folder/"wire.json",inner["wire.json"])["lanes"]["server_to_client"]["frames"]
    lo,hi = [s["pc"]["tcp"]["bytes_received"] for s in samples]
    left,right = [s["nas"]["tcp"]["snd_mss"] for s in samples]
    require(left == right, "MSS drift")
    out = segment_count(frames, lo, hi, left)
    delta = {}
    for side in ("nas","pc"):
        a,b = [s[side]["tcp"] for s in samples]
        delta[side] = {}
        for k in (*row["tcp"][side], "data_segs_in","bytes_sent"):
            d = b[k]-a[k]
            require(d >= 0 and row["tcp"][side].get(k,d)==d, "counter mismatch")
            delta[side][k] = d
    tx,rx = delta["nas"],delta["pc"]
    require(tx["bytes_sent"]-tx["bytes_retrans"]==tx["bytes_acked"]==hi-lo, "byte accounting")
    edges = row["delivery_ns"]
    return dict(out, slot=row["slot"], mss=left, tcp=delta,
                gap_segments=tx["data_segs_out"]-rx["data_segs_in"],
                received_minus_model=rx["data_segs_in"]-out["segments_by_frames"],
                retrans_minus_full_mss_B=tx["bytes_retrans"]-left*tx["total_retrans"],
                long_between=sum(y-x >= 500000000 for x,y in zip(edges,edges[1:])))


def audit(z):
    require(read(z/"a/freeze.json", RESUME)==forecast(), "freeze")
    root = z/"physical/phy01-r2-smb96-baab-01"
    report = replay(root,BATCH,inverse=True)
    require(report["paired"] and report["stop"] is None, "incomplete")
    return dict(schema="phy01-resume-2", baseline=baseline(z/"physical/preflight-04.json"),
                scope="Same 96, RAM 49 MiB QD1. TCP_INFO counters across the payload window only.",
                inverse=report, transport=[transport(root,r) for r in report["rows"]])


if __name__=="__main__":
    print(json.dumps(audit(Path(sys.argv[1]).resolve()), indent=2, sort_keys=True))
