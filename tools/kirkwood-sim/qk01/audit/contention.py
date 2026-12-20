# SPDX-License-Identifier: GPL-3.0-or-later
"""Reproduce the core matrix from the published NIC and NBD geometries."""
import argparse
import gzip
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import bridge
import core_inputs
import shared
from k6.common import canonical, decode, digest, require, write

ALIGNMENTS = ("early", "center", "late")
FIELDS = ("id", "member", "op", "sector", "sectors", "fua", "submit", "complete")
GEOMETRY = "1598fbd70f95950c765576254dedee77d0e19f19e7601a87023a6efc5c470f81"
PACKET = "64c59dc803d9cf81231d28f7fb7ae38a2b567005b5ec7b856a5215e1bdc538a9"


def compact(result):
    rows = {}
    for key, row in result["scenarios"].items():
        t, bus = row["total"], row["memory"]
        rows[key] = dict(cpu_busy_ns=t["cpu_busy_ns"], cpu_idle_ns=t["cpu_idle_ns"],
                         dma_ns=t["dma_ns"], cpu_dma_overlap_ns=t["cpu_dma_overlap_ns"],
                         engine_ns=t["engine_ns"], autonomous_ns=t["autonomous_ns"],
                         cpu_device_overlap_ns=t["cpu_device_overlap_ns"],
                         ready_wait_ns=row["cpu_queue"]["first_dispatch_ns"],
                         preemption_wait_ns=row["cpu_queue"].get("preempted_ns", 0),
                         memory_wait_ns=bus["wait_ns"], sata_wait_ns=row["storage"]["queue_wait_ns"],
                         engine_wait_ns=row["producers"]["queue_wait_ns"],
                         drain_ns=row["drain_ns"], get_p95_ns=row["get_probes"]["p95_ns"],
                         get_max_ns=row["get_probes"]["max_ns"], drops=row["nic"]["drops"])
    return dict(matrix_sha256=digest(canonical(result)), scenarios=rows,
                differences={k:v["get"] for k,v in result["differences"].items()})


def export(packet, outputs, target):
    from qk import read
    p = core_inputs.project(read(packet), "center")
    require(p["input_sha256"] == PACKET and p["members"] == ["sdb", "sdc"], "recheck only")
    p.pop("frames")
    p.pop("alignment")
    for job in p["jobs"]:
        job.pop("placement")
    p["events"] = [[r[k] for k in FIELDS] for r in p["events"]]
    results = {a:compact(decode((outputs/(a+".json")).read_bytes())) for a in ALIGNMENTS}
    target.mkdir()
    (target/"members.json.gz").write_bytes(gzip.compress(canonical(p), mtime=0))
    write(target/"results.json", dict(source_kind="simulated", fit_allowed=False,
                                      feedback=False, alignments=results))


def verify(folder, *, observer_factory=None):
    raw = (folder.parent/"net-v1/geometry.json.gz").read_bytes()
    require(digest(raw) == GEOMETRY, "companion capture")
    original = [dict(t_us=t, direction=d, length=n, service=s)
                for t,d,n,s in decode(gzip.decompress(raw))]
    base = decode(gzip.decompress((folder/"members.json.gz").read_bytes()))
    require(base["input_sha256"] == PACKET and base["fit_allowed"] is False, "wrong origin")
    events = [dict(zip(FIELDS, r, strict=True), clock="host", status="ok") for r in base["events"]]
    result = decode((folder/"results.json").read_bytes())
    for alignment in ALIGNMENTS:
        frames, jobs = [], []
        for j in base["jobs"]:
            window = original[j["source_begin"]:j["source_end"]]
            placement = core_inputs._place(window, j, alignment, frames)
            jobs.append(dict(j, placement=placement))
        p = dict(base, frames=frames, jobs=jobs, events=events, alignment=alignment)
        observers = observer_factory(p) if observer_factory else None
        actual = shared.matrix(p, observers=observers)
        require(compact(actual) == result["alignments"][alignment], "matrix mismatch")
        if observers:
            for name, observer in observers.items():
                observer.check(actual["scenarios"][name])
        print("PASS", alignment, len(frames), "frames", len(events), "member operations",
              len(actual["scenarios"]), "schedules")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    cli.add_argument("--export", nargs=2, type=Path, metavar=("PACKET", "RUN"))
    args = cli.parse_args()
    if args.export:
        export(*args.export, args.folder)
    verify(args.folder)
