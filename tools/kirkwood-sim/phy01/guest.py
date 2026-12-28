# SPDX-License-Identifier: GPL-3.0-or-later
"""Replay the private serial log from the unmodified candidate MD load test."""
from pathlib import Path
from hashlib import sha256
import json
import re
import sys
from .tx import require


def extract(folder):
    lines = (folder/"inputs").read_text().splitlines()
    sources = {Path(path).name: pin for pin,path in (line.split("  ",1) for line in lines)}
    require(len(sources)==10 and sources["test-md-load-qemu.py"]==
            "3b27b826c369c4f13a030b376644f3f9c495c59841e6cb1f89dbe5753584a26e", "fixture")
    raw = (folder/"md.console").read_bytes()
    text = raw.decode("ascii",errors="replace").splitlines()
    require(any(line.startswith("Linux version 6.12.119 ") for line in text), "guest kernel")
    markers = [line for line in text if line.startswith(
        ("DIRECT_START_BLOCKED","OWNED ","RESTORED ","OBSERVED ","FINISHED "))]
    modes = ["rw:ro","ro:ro","ro:rw","rw:rw"]
    require(markers[:2]==["DIRECT_START_BLOCKED","OBSERVED passed"] and
            markers[10:]==["FINISHED replace","FINISHED timeout"], "incomplete run")
    positions = {}
    for i,mode in enumerate(modes):
        found = re.fullmatch("OWNED "+mode+r" (\d+) / 522112",markers[2+2*i])
        require(found and 0<int(found[1])<522112 and markers[3+2*i]=="RESTORED "+mode, "cancel")
        positions[mode]=int(found[1])
    progress = [list(map(int,line.split()[1:])) for line in text if line.startswith("PROGRESS ")]
    rows = [r for r in progress if 0<r[0]<r[1]]
    require(all(len(r)==5 and 0<=r[0]<=r[1]==522112 for r in progress)
            and all(a<=b for x,y in zip(progress,progress[1:]) for a,b in zip(x,y))
            and len(rows)>=2, "progress")
    copies=rows[-1][-1]-rows[0][-1]
    result=(folder/"run.log").read_bytes()
    require(f"PASS RAID1 {rows[0][0]} to {rows[-1][0]} / 522112 sectors, {copies} verified ext4 copies under load".encode()
            in result and copies>0, "external test")
    return dict(schema="phy01-md-guest-v1",sources=sources,console_sha256=sha256(raw).hexdigest(),
                result_sha256=sha256(result).hexdigest(),fit_allowed=False,physical=False,
                positions_sectors=positions,verified_copies_between_positive_samples=copies,
                columns=["done_sectors","total_sectors","md_sectors_read","md_sectors_written","copies"],
                progress=progress,markers=markers)


if __name__=="__main__":
    print(json.dumps(extract(Path(sys.argv[1])),indent=2,sort_keys=True))
