"""SCHED-00. Extend only the synthetic RAID1-OPT-02 guest, in a fresh directory."""
from pathlib import Path
import os
import subprocess as sp
import sys
from types import SimpleNamespace

PARENT = "11f62d77d875f4bd9d5f309120771cd2bef9480f"
CASES = [(x, -1) for x in (200000,8192,16384,24576,32768,40960,49152,65536)]
CASES += [(0, 0), (200000, 80), (32768, 80), (32768, 650)]


PHASES = [(32768, ms) for ms in (20, 650, 1020)]

def cases(order):
    seq = CASES if order < 2 else PHASES
    return seq[::-1] if order % 2 else seq


def run(lab, out, order):
    if order not in range(4):
        raise ValueError("order")
    os.umask(0o077)
    if os.getpriority(os.PRIO_PROCESS, 0) < 19:
        os.setpriority(os.PRIO_PROCESS, 0, 19)
    if any((p/"STOP").exists() for p in (out, out.parent)):
        raise ValueError("reserved")
    out.mkdir()
    with (out/"source.tar").open("xb") as f:
        sp.run(["git","-C",Path(__file__).resolve().parents[3],"archive",PARENT,"tools/raid1-opt-01/guest","tools/raid1-opt-02/guest",
                "buildroot/full-system/storage-layout/test-native-raid-modes-qemu.py",
                "buildroot/full-system/test-raid-startup-qemu.py","buildroot/phase5/test-services-qemu.py"],
               check=True, stdout=f)
    sp.run(["tar","-xf","source.tar"],check=True,cwd=out)
    base = out/"tools/raid1-opt-01/guest"
    sp.run(["patch","-p0","-i",Path(__file__).resolve().with_name("late.patch")], cwd=base,check=True)
    s = base/"guest.sh"
    script = s.read_text()
    a = script.index('    echo 200000')
    b = script.index('    wait_done', a)
    phases = cases(order)
    script = script[:a]+''.join(
        f'    echo {cap or 200000} > "$md/sync_speed_max"\n    ./measure {cap} {delay}\n'
        for cap, delay in phases)+script[b:]
    s.write_text(script)
    sys.path.insert(0,str(out/"tools/raid1-opt-02/guest"))
    import launch as l
    work = lab/"lab-results/raid1-opt-01/c"
    l.src = lab/"lab-results/raid1-opt-02/c/kit"
    p = l.base.inputs(lab,work)
    p["kernel"] = l.src/"native"
    l.check(l.sha(p["kernel"]) == l.PINS["native"], "zImage")
    l.base.setup = l.setup
    l.base.pexpect = SimpleNamespace(spawn=l.exact,EOF=l.base.pexpect.EOF)
    disk = l.base.FIX["mbr_disk"]
    def enlarge(path, size, parts):
        l.check(parts[-1] == (0xfd,2048,128*1024), "fixture")
        disk(path,132*l.base.M,parts[:-1]+[(0xfd,2048,256*1024)])
    l.base.FIX["mbr_disk"] = enlarge
    l.base.boot(p, l.CASES[1], "LDMIA-U", "perf", out/"boot",work)


if __name__=="__main__":
    run(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), int(sys.argv[3]))
