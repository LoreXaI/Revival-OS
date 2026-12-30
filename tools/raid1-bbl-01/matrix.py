"""Adapt the pinned native RAID functional suite, keeping disposable media and ABI checks."""
from pathlib import Path
import json
import re
import subprocess as sp
import sys
from types import SimpleNamespace
from g13 import require, sha, one

lab, previous, image, dest = (Path(a).resolve() for a in sys.argv[1:5])
src = previous/"tools/raid1-opt-02/guest"
require(sha(src/"launch.py") == "c3918335477d9c2f48548132616688b0b1e0bbb2e16dd2ce2d8e0626ccf796b0","launcher")
sys.path.insert(0,str(src))
import launch as l

b = l.base
require(sha(b.HERE/"run.py") == "6a76c359d0218293a89ac3c816d4a86f23781278d0f2f0c479bc3323f025280f","driver")
work = lab/"lab-results/raid1-opt-01/c"
require(image.is_file() and image.stat().st_size==128<<20 and
        sha(image)==json.loads((image.parent/"p1.json").read_text())["p1"],"input")
l.src = lab/"lab-results/raid1-opt-02/c/kit"
p = b.inputs(lab,work)
p["root_md"] = image
b.pexpect = SimpleNamespace(spawn=l.exact,EOF=b.pexpect.EOF)


def stage(folder,p,tag,mode,case,work):
    image,_ = l.setup(folder,p,tag,mode,case,work)
    kit = folder/"kit"
    g = kit/"guest.sh"
    require(sha(g) == "45086baa6caf450746a2f09dc6d75101af7447d0998f082b2dd13a5e917be3bb","fixture")
    s = g.read_text()
    if bitmap:
        s = one(s, "--bitmap=none","--bitmap=internal")
    s = one(s, "mkfs.ext4 -q", """observe_bbl() {
    rc=0
    /usr/sbin/revival-storage-health-c bbl "$md" >/tmp/result || rc=$?
    echo MIRROR "$rc" "$(cat /tmp/result)"
    if test "$level:$count" = raid1:2; then
        test "$rc" = 0
    else
        test "$rc" = 4
    fi
}
observe_bbl
mkfs.ext4 -q""")
    s = one(s, 'mdadm --assemble --readonly --run "$dev" $parts', '''if test "$level:$count" = raid1:2; then
        for disk in $parts; do mdadm --examine "$disk"; done
    fi
    mdadm --assemble --readonly --run "$dev" $parts
    observe_bbl''')
    g.write_text(s)
    manifest = {f.name:sha(f) for f in sorted(kit.iterdir()) if f.name!="checks"}
    (kit/"checks").write_text("".join(f"{h}  {n}\n" for n,h in manifest.items()))
    image.unlink()
    sp.run(["mkfs.ext4","-qF","-d",kit,image,"16M"],check=True,stdout=sp.DEVNULL)
    return image, manifest


b.setup = stage
dest.mkdir(exist_ok=True)
cases = [(c,False) for c in b.CASES] + [(("raid1",2,m),True) for m in ("1.0","1.2")]
for i in list(map(int,sys.argv[5:])) or range(len(cases)):
    case,bitmap = cases[i]
    require(not (dest/"STOP").exists(), "stop")
    target = dest/str(i)
    b.boot(p,case,"LDMIA-U","compat",target,work)
    t = (target/"console").read_text()
    scans = [json.loads(x[2:]) for x in re.findall(r"^MIRROR (.+)$",t,re.M)]
    pair = case[:2] == ("raid1",2)
    require(len(scans) == (1 if i==0 else 2) and all(s["status"]==("clear" if pair else "unknown") for s in scans),"scope")
    require(t.count("payload: OK") >= 3 and "FINISH rc=0" in t, "verification")
    row = dict(case=case,bitmap_requested=bitmap,p1=sha(image),
               console=sha(target/"console"),observations=len(scans),status=scans[0]["status"])
    if pair:
        row["features"] = re.findall(r"Feature Map : (0x[0-9a-f]+)",t)
        row["log"] = re.findall(r"Bad Block Log : (.+)",t)
        require(row["features"] == ["0x1" if bitmap else "0x0"]*2, "feature")
        require(len(row["log"])==2 and all("512 entries available" in msg for msg in row["log"]), "BBL")
    b.write(target/"result.json",row)
