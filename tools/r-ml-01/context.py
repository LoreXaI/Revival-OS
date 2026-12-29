"""Offline R-ML-01 historical inventory and independent ARM32 geometry oracle."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess


ROOT = Path(__file__).resolve().parents[2]
REVS = {
    "main": "9b23c442bbd9886ce3a7eca41c83107bad93c1a0",
    "candidate/1.91": "c2d0cab569d378afee69eaf8322e2450eb82db93",
    "experimental/kirkwood-sim": "295f13f24b0ab5d30ae929c0906ff4b455eb888c",
    "experimental/sched-01": "2c5585bb816f90dec302f9b84b1b4df672c7a446",
    "experimental/raid1-opt-01@v11": "9a7a4b6ae0920edc808cab3b87727ce3ebd06c03",
    "experimental/raid1-opt-01": "0efa96ce17ba063ffcb97576b12ccda0a46c885c",
}
WIKI = "wiki/docs/testing/"
RAID = "tools/raid1-opt-01/"
SIM = "tools/kirkwood-sim/sim08/release/"
RESUME = RAID + "guest/pacing/resume/"
OPT = "experimental/raid1-opt-01"
SIMULATOR = "experimental/kirkwood-sim"
PATCHES = "buildroot/board/ts419/patches/linux/"
DOCS = {
    "main": "metodo-laboratorio laboratorio opportunita",
    SIMULATOR: ("eth06 eth06-f6 sim07 sim07c mem04 mem04b mem04c mem04c-phy "
                "mem04c-ram1 phy01 sim08"),
    "experimental/sched-01": ("sched01-mem04c sched01-dipendenze "
                              "sched01-geometria sched01-raid"),
    OPT: "raid1-opt-01 raid1-opt-01-drenaggi",
    OPT + "@v11": "raid1-opt-01",
}
INPUTS = {
    "candidate/1.91": [
        "kernel/patches/6.12/series",
        PATCHES + "0008-md-fix-zero-tick-accounting.patch",
        PATCHES + "0009-md-check-depth-4.patch",
    ],
    SIMULATOR: [SIM + name for name in
                ("carry.h", "gate.inc", "drbd.py", "barrier.py", "images.sha256")],
    OPT: [RAID + name for name in ("C4.patch", "BITMAP.patch", "LDMIA.patch",
                                   "guest/modules.sha256", "guest/run.py")] +
         [RESUME + name for name in ("poll.c", "inject.py", "drains.py", "ramp.py",
                                     "idle/adapt.py", "idle/validate/write/filter.py")],
}
EVIDENCE = {
    SIMULATOR: ("eth06/val-94-v1 sim07/v1 sim07/v2 sim07c/v1 mem04/v1 mem04b/v1 "
                "mem04c/v1 mem04c/ram1 phy01/resume-v1 sim08/v1 sim08/v2").split(),
    OPT: [f"raid1-opt-01/v{i}" for i in range(1, 11)],
    OPT + "@v11": ["raid1-opt-01/v11"],
}
LOCAL = {
    "96.config": "e6f1dd0846f208efe38330dc95c6bc0ce3b46c450e68a847b108ae424d547d06",
    ".config": "124afb7a79075f7d2e7591b308c956a0bde3a5638bf9ab8f500967be4b8493a9",
    "drivers/md/raid1.h": "fe4831cd3b81710fae1966dd90319f4e1dd593ba4237aa7ad5c2ee5884ceef20",
    "include/linux/hash.h": "3619d01cd90fdaa882cccd85e1dfefe200de0578f7e2f5ccccb8cda9add4629c",
    "drivers/md/md.c": "a35c725362a78ab10d8df88ec8b8823107c49895931f9a8905f97bde1112ced1",
    "drivers/md/raid1.c": "2b3105f8fdb2005a36ad3fe5dce3c1525f293bc583eb9a208144b06d148a8d00",
}
UNIT = 1 << 17


def bucket(sector):
    """Linux 6.12.119 sector_to_idx, sector in logical MD units of 512 B."""
    if type(sector) is not int or not 0 <= sector < 1 << 64:
        raise ValueError("invalid MD sector")
    return (((sector >> 17) * 0x61C88647) & 0xFFFFFFFF) >> 22


def geometry():
    seen = {}
    for region in range(1025):
        idx = bucket(region * UNIT)
        if idx in seen:
            break
        seen[idx] = region
    alias = next(r for r in range(1, 1025) if bucket(r * UNIT) == 0)
    if (seen[idx], region, idx, alias) != (6, 616, 298, 987):
        raise ValueError("unexpected first collision")
    if (bucket(UNIT - 1), bucket(UNIT), bucket((1 << 32) * UNIT)) != (0, 391, 0):
        raise ValueError("bad sector boundary or ARM32 truncation")
    return dict(region_sectors=UNIT, first_8=[bucket(i * UNIT) for i in range(8)],
                first_collision=[seen[idx], region], index=idx, first_zero_alias=alias)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def show(branch, path):
    return subprocess.check_output(["git", "show", f"{REVS[branch]}:{path}"], cwd=ROOT)


def inventory(branch):
    paths = [WIKI + doc + ".md" for doc in DOCS.get(branch, "").split()]
    paths.extend(INPUTS.get(branch, []))
    hashes = {path: sha(show(branch, path)) for path in paths}
    for release in EVIDENCE.get(branch, []):
        base = WIKI + "evidence/" + release + "/"
        checksums = show(branch, base + "SHA256SUMS.txt")
        hashes[base + "SHA256SUMS.txt"] = sha(checksums)
        manifest = show(branch, base + "manifest.json")
        if not any(row.split() == [sha(manifest), "manifest.json"]
                   for row in checksums.decode().splitlines()):
            raise ValueError(f"{base}manifest mismatch")
        hashes[base + "manifest.json"] = sha(manifest)
    return dict(commit=REVS[branch], sha256=hashes)


def ramp():
    """Rebuild intersections from timestamps, separating drains from reads."""
    data = show(OPT, WIKI + "evidence/raid1-opt-01/v6/samples.json")
    if sha(data) != "194d6af3562885e2b8da93c2e63f701d330618644995b7cf18a065d7c9af4c23":
        raise ValueError("unexpected RAMP extract")
    source = json.loads(data)
    result = []
    for boot in source["series"]["ramp"]:
        if boot["tag"] != "C4":
            continue
        for post in (0, 4):
            row, = [r for r in boot["rows"] if r["depth"] == 4 and r["probe"]
                    and r["post"] == post and r["policy"] == "native"]
            io = row["ordinary"]
            events = []
            distinct = set()
            for values in row["events"]:
                e = dict(zip(source["columns"], values, strict=True))
                zero = e["zero"]
                if not row["ready_ns"] < zero < row["finish_ns"]:
                    continue
                new = any(e["drain_ns"] < t <= e["resume"] for t in io["complete"])
                if post == 4 and e["poll"] != int(new):
                    raise ValueError("poll and completion indicator disagree")
                hit = {i for i, (a, b) in enumerate(zip(io["complete"], io["read_return"]))
                       if a <= zero < b}
                distinct.update(hit)
                delivered = any(zero < t <= e["next_call_ns"] for t in io["delivery"])
                events.append((new, bool(hit), delivered, e["switch_in_action"] > 0))
            parts = []
            for new in (False, True):
                selected = [x for x in events if x[0] == new]
                parts.append(dict(new_completion=new, n=len(selected),
                                  mask=int(new) if post == 4 else None,
                                  after_endio=sum(x[1] for x in selected),
                                  delivered=sum(x[2] for x in selected),
                                  after_endio_delivered=sum(x[1] and x[2] for x in selected),
                                  switched=sum(x[3] for x in selected)))
            result.append(dict(order=boot["mode"], post=post, distinct_reads=len(distinct),
                               with_successor=sum(i + 1 < len(io["complete"]) for i in distinct),
                               groups=parts))
    return result


def v10_deltas():
    """Reconstruct service and whole-window rates at identical 2 x 8 MiB dose."""
    base = WIKI + "evidence/raid1-opt-01/v10/"
    data = show(OPT, base + "writers.json")
    if sha(data) != "3d71b8b360b9ce1051760a9609a602b54c5adfc2ffbc1298918962825be841d8":
        raise ValueError("unexpected writer extract")
    out = []
    for boot in json.loads(data)["boots"]:
        ref = {r["kind"]: r for r in boot["rows"] if r["post"] == 0}
        for row in boot["rows"]:
            if not row["post"]:
                continue
            original = ref[row["kind"]]
            ref_ns, test_ns = [max(j["duration_ns"] for j in r["jobs"])
                               for r in (original, row)]
            out.append(dict(set=boot["name"], order=boot["order"], kind=row["kind"],
                            policy=row["post"], service_pct=round(100*(ref_ns/test_ns-1), 2),
                            bundle_pct=round(100*(original["wall_ns"]/row["wall_ns"]-1), 2)))
        if boot["name"] == "writers":
            direct = [(i, r) for i, r in enumerate(boot["rows"], 1) if r["kind"] == 3]
            a, = [r for i, r in direct if r["post"] == 4]
            b, = [r for i, r in direct if r["post"] == 19]
            pair = [max(j["duration_ns"] for j in r["jobs"]) for r in (a, b)]
            out.append(dict(set="direct19_vs_R", order=boot["order"], kind=3,
                            positions={r["post"]: i for i, r in direct},
                            service_ns_R_19=pair, drains_yields_R_19=[r["counts"][:2] for r in (a,b)],
                            service_pct=round(100*(pair[0]/pair[1]-1), 2),
                            bundle_pct=round(100*(a["wall_ns"]/b["wall_ns"]-1), 2)))
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--linux", type=Path, help="RAID1-OPT-01 REF guest source tree")
    parser.add_argument("--config96", type=Path, help="H3 96 kernel .config")
    args = parser.parse_args()
    for name, digest in LOCAL.items():
        if name == "96.config":
            path = args.config96
        else:
            path = args.linux / name if args.linux else None
        if path and sha(path.read_bytes()) != digest:
            raise ValueError(f"mismatch for {name}")
    print(json.dumps(dict(git={branch: inventory(branch) for branch in REVS},
                          local_reference_sha256=LOCAL, arm32=geometry(),
                          ramp_v6=ramp(), historical_v10=v10_deltas()), indent=2, sort_keys=True))
