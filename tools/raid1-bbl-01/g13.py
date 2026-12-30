"""Private G13 replay with the actual staged Health binary, no TAP or host block devices."""
import hashlib
import json
from pathlib import Path
import subprocess as sp
import sys

KERNEL = "0617104b59e22ef2e085a6d7f631ed4fceb9ba8482be71a6f1a545481d435b52"
PINS = {
    "read.c":"61b138b6a01d2a6ce33ee8c6804d247a121d251bafa6c87c8b4dba9f23b91f39",
    "reboot.sh":"c909a5dbbbd4032b097806b735b3c44f687bac46db21907c59b801ef5e63637d",
    "retry.py":"407d7b509d4f67c2d69ef5d62bd38001a81947393ddd6ce2e1827427a00b18ba",
    "retry.sh":"aa37f82678905453c84dc86ce242761a0b7784c09e0ca7a5c78db0f0d0f139b9",
}


def sha(f):
    return hashlib.sha256(f.read_bytes()).hexdigest()


def require(ok, label):
    if not ok:
        raise ValueError(label)


def one(text, key, value):
    require(text.count(key) == 1, key)
    return text.replace(key, value)


def prepare(lab, previous, image, dest):
    recipe = lab/"lab-results/diag-v3/c/rr-final/residual/g13/recipe"
    for name, pin in PINS.items():
        require(sha(recipe/name) == pin, name)
    dest.mkdir()
    kit = dest/"recipe"
    kit.mkdir()
    require(image.is_file() and image.stat().st_size==128<<20 and
            sha(image)==json.loads((image.parent/"p1.json").read_text())["p1"],"input")
    (kit/"image").write_text(str(image))
    (kit/"health").write_bytes(sp.check_output(["debugfs","-R","cat /usr/sbin/revival-storage-health-c",image]))
    (kit/"read.c").write_bytes((recipe/"read.c").read_bytes())
    for name in ("retry.sh", "reboot.sh"):
        s = one((recipe/name).read_text(), '    echo STATE-END "$1"', '''    echo STATE-END "$1"
    case "$1" in recovering|second-recovery) return;; esac
    rc=0
    cmp /mnt/health /usr/sbin/revival-storage-health-c\n    /usr/sbin/revival-storage-health-c bbl "$md" >/tmp/bbl || rc=$?
    echo BBL "$1" "$rc" "$(cat /tmp/bbl)"''')
        (kit/name).write_text(s)
    r = one((recipe/"retry.py").read_text(), "    manifest={", """    (kit/'health').write_bytes((here/'health').read_bytes())
    (kit/'health').chmod(0o755)
    manifest={""")
    r = one(r,"p=b.inputs(lab,work)", """p=b.inputs(lab,work)
p['root_md']=Path((here/'image').read_text())""")
    (kit/"retry.py").write_text(r)
    with (dest/"host.log").open("x") as log:
        sp.run([sys.executable,"-B",kit/"retry.py",lab,previous/"tools/raid1-opt-02/guest",
                previous/"trace/obj/arch/arm/boot",dest/"run",KERNEL,dest],check=True,
               stdout=log,stderr=sp.STDOUT)


def audit(dest):
    d = dest/"run"
    logs = [d/p for p in ("console1", "console2", "fault0/console")]
    expected = [["baseline","latent","reassembled"],["reboot-ro","reboot-rw","restored"],
                ["reboot-ro","reboot-rw","verified"]]
    result = []
    for i, log in enumerate(logs):
        lines = log.read_text().splitlines()
        require("FINISH rc=0" in lines and not any("Oops:" in x or "Kernel panic" in x for x in lines), "boot")
        rows = [line.split(" ",3) for line in lines if line.startswith("BBL ")]
        require([r[1] for r in rows] == expected[i], "coverage")
        for _, name, rc, raw in rows:
            v = json.loads(raw)
            bad = name in ("latent","reassembled") or i == 1 and name.startswith("reboot-")
            require(rc == ("3" if bad else "0") and v["status"] == ("risk" if bad else "clear"), name)
            require(v["unknown"] == 0 and v["sectors"] == [1920 if bad else 0,0], "sectors")
            require(v["pending"] == [0,0] and v["overlap"] == 0 and
                    v["flags"] == [3 if name=="latent" else 0,0], "flags")
            result.append(dict(boot=i+1, state=name, rc=int(rc), **v))
    require('Write (sector 34816, count 1920)' in (d/"trace1").read_text(), "fault")
    return dict(kernel=KERNEL, p1=json.loads((d/"fault0/start.json").read_text())["boot"]["root_md"], health=sha(dest/"recipe/health"), observations=result,
                console_sha256=[sha(f) for f in logs])


if __name__ == "__main__":
    if len(sys.argv)==5:
        prepare(*(Path(a).resolve() for a in sys.argv[1:]))
    print(json.dumps(audit(Path(sys.argv[-1])),indent=2,sort_keys=True))
