"""Public cross-checks. Full replay needs the sealed guest outputs."""
import json
from pathlib import Path
import sys
from archive import require, sha


def read(name):
    return json.loads((root/name).read_bytes())


root=Path(sys.argv[1])
manifest=read("manifest.json")
require(manifest["topic"]=="raid1-bbl-02", "campaign")
for name,digest in manifest["attachments"].items():
    require(sha((root/name).read_bytes())==digest, name)
md=read("md.json")
require(len(md["receipts"])==18 and md["metadata_fault"]["rc"]==0 and
        md["metadata_fault"]["reconcile"]=="mixed" and
        md["metadata_fault"]["verify"]=="rejected", "MD partial update")
wide=md["profiles"]["wide"]
require(wide["array"]==wide["data_size"]==3903891112 and wide["super_offset"]-wide["array"]==256,
        "QNAP geometry")
require(all(set(r["changed_bytes"])<={186,187,188,189,190,191,216,217,218,219}
            for p in md["profiles"].values() for r in p["members"]), "delta")
fault=md["data_faults"]
require(fault["d-exact"][-1]["degraded"]==1 and
        fault["d-exact-migrate"][-1]["degraded"]==0 and
        fault["d-exact-migrate"][-1]["status"]=="risk", "write error")
matrix=read("matrix.json")
build=read("build.json")
require(build["source"]==build["rollback"]==md["boot"]["root_md"] and
        build["p1"]!=build["source"] and not build["signed_for_device"] and
        len(build["changed_files"])==7 and build["entries"]==1626,"composition")
require(len(matrix)==14 and len({(*r["case"],r["bitmap_requested"]) for r in matrix})==14 and
        all(r["p1"]==build["p1"] for r in matrix),"matrix")
pairs=[r for r in matrix if r["case"][:2]==["raid1",2]]
require(len(pairs)==4 and all(r["reserve"]=="ready" and r["features"]==
        (["0x1"] if r["bitmap_requested"] else ["0x0"])*2 for r in pairs),"create")
g=read("g13.json")
require(g["p1"]==build["p1"] and [r["status"] for r in g["observations"]]==
        ["clear"]+["risk"]*4+["clear"]*4,"G13")
jobs=read("jobs.json")
require(len(jobs)==10 and {r["case"] for r in jobs}==
        set("clean kill busy silent idle resume rw sysro sb0 sb1".split()),"jobs")
for r in jobs:
    for binary,name in (("managed","storage-layout-managed"),("storage-bbl-meta","storage-bbl-meta")):
        require(r["binaries"][binary]==build["files"]["/usr/libexec/revival/"+name],"overlay")
    require((r.get("archive",{}).get("files")==5)==(r["case"]!="busy"), "backup")
require(read("validator.json")["total"]==168 and read("boundary.json")["refusals"]==12,"negative controls")
checks=read("checks.json")
require(checks["repeat_during_job"]=="refused" and checks["archive"]=="PASS 26 archive cases" and len(checks["cold"])==2 and
        len(set(checks["loopback"]))==4, "services and cold")
for name in ("smb","nfs"):
    a,b=checks["stop_start_uptime_ms"][name]
    start,end=checks["active_stop_start_uptime_ms"][name]
    require(0<start<end,"active window")
    event=checks["during"][name]
    require(0<a<b and 0<event["start_bytes"]<8388608 and
            event["start_bytes"]<=event["matched_bytes"]<=8388608 and
            (event["matched_bytes"]==8388608 or event["exit"]!=0),"service "+name)
print("PASS synthetic MD, composition, G13, activation, recovery, service windows, active readers and export")
