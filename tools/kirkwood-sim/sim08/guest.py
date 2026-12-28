"""Private lab only. Reuse the pinned B05 guest and its integrity checks."""

import argparse
import hashlib
import json
import os
import runpy
import struct
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = HERE.parent / "sim07b/guest/runner.py"
# READ KiB, maintenance MiB/s, lead ms, S5
CASES = {
    "early": [(1024, 32, 5250, 1)],
    "late": [(1024, 32, 5750, 1)],
    "curve": [
        (8192, 0, 5000, 0),
        (2048, 0, 5000, 0),
        (1920, 0, 5000, 0),
        (1024, 0, 5000, 0),
    ],
    "base": [(1024, 0, 5000, 0), (1024, 32, 1000, 0), (1024, 32, 5000, 0)],
    "first": [(1024, 32, 5000, 1)],
    "second": [(1024, 32, 5500, 1)],
    "contrast": [(1024, 32, 5000, 0), (1024, 24, 5000, 1), (2048, 32, 5000, 1)],
    "sizes": [
        (2048, 0, 5000, 0),
        (1024, 0, 5000, 0),
        (960, 0, 5000, 0),
        (960, 32, 5000, 1),
    ],
}


def cmd(*words):
    return (
        "printf '" + "".join(f"\\{b:03o}" for b in struct.pack("<4I", *words)) + "' >&8"
    )


def compose(src):
    def edit(old, new):
        nonlocal src
        assert src.count(old) == 1, old
        src = src.replace(old, new)

    edit("dir=D)", "dir='/dev/shm')")
    edit(
        "exec(compile(text",
        """if ALT:
    assert text.count('if args.dual: cmd') == 1
    text=text.replace('if args.dual: cmd', "run('truncate','-s','4M',w/'s5'); cmd+=['-drive',f'file={w}/s5,if=scsi,format=raw,cache=writethrough']\\n        if args.dual: cmd")
exec(compile(text""",
    )
    edit(
        "    vm=Trial(w)",
        """    if ALT: IN['kernel']=ALT
    log('boot08',image=sha(IN['kernel']))
    vm=Trial(w)""",
    )
    edit(
        "        setting=1048576",
        """        setting=cap<<10
        lead, capture = CASES[idx][2:]""",
    )
    edit(
        "        pre=snap()",
        """        if capture:
            vm.sh('exec 8<>/proc/phy01 && '+START)
        pre=snap()""",
    )
    edit('&& sleep 5")', '&& sleep "+str(lead//1000))')
    edit(
        "        ram('pre-'",
        """        if lead%1000: time.sleep((lead%1000)/1000)
        ram('pre-'""",
    )
    edit(
        "        before=snap()",
        """        def counters(stage):
            out=vm.sh('cat /proc/net/snmp /proc/net/netstat')
            (evidence/stage).write_text(out)
        counters('net-in')
        before=snap()""",
    )
    edit(
        "        final=edge()",
        """        final=edge()
        counters('net-out')""",
    )
    edit(
        "        assert not r.returncode",
        """        if capture:
            vm.sh(STOP+' && cat <&8 > /dev/sdd && exec 8>&- && sync')
            raw=(w/'s5').read_bytes()
            count=struct.unpack_from('<I',raw,20)[0]
            assert 0<count<65536
            (evidence/'s5.bin').write_bytes(raw[:64*(count+1)])
        assert not r.returncode""",
    )
    edit(
        "    initial_ram=ram",
        """    (D/'tasks').write_text(vm.sh('cat /proc/[0-9]*/comm', check=False))
    initial_ram=ram""",
    )
    edit(
        "    ram('released')",
        """    ram('released')
    if GUARD:
        for i in range(2):
            assert snap()['status']==idle
            vm.sh("echo 32768 >"+md+"/sync_speed_max && echo check >"+md+"/sync_action && sleep 1")
            running=snap()
            assert running['status'][0]=='check' and running['status'][2:]==['0','0']
            vm.sh("echo idle >"+md+"/sync_action && echo system >"+md+"/sync_speed_max")
            stopped=snap()
            assert stopped['status']==idle and stopped['speed_max']==pre['speed_max']
            log('cancel',idx=i,running=running,stopped=stopped)""",
    )
    return src


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("case", choices=CASES)
    parser.add_argument("image", type=Path, nargs="?")
    args = parser.parse_args()
    base = runpy.run_path(str(BASE))
    b = base["b03"]
    src = compose(base["compose"]())
    cases = CASES[args.case]
    alt = args.image and args.image.resolve()
    if alt:
        assert (b["sha"](alt) + "  " + alt.name) in (
            HERE / "images.sha256"
        ).read_text().splitlines()
    assert alt or not any(c[3] for c in cases)
    out = args.out.resolve()
    out.mkdir(mode=0o700)
    plan = {
        "case": args.case,
        "cases": cases,
        "inputs": b["PINS"],
        "adapter": b["sha"](Path(__file__)),
        "image": b["sha"](alt) if alt else "stock",
        "code": hashlib.sha256(src.encode()).hexdigest(),
    }
    (out / "plan.json").write_text(json.dumps(plan, sort_keys=True))
    os.environ.update(
        A=str(b["A"].resolve()), H=str(out), T=str(b["TREE"].resolve()), LABEL="b03"
    )
    space = {
        "__file__": str(b["F6"] / "g1.py"),
        "ORDER": [(c, bool(l)) for c, l, _, _ in cases],
        "LIMITS": [l * 1024 for _, l, _, _ in cases],
        "CASES": cases,
        "ALT": alt,
        "GUARD": args.case in ("early", "late"),
        "START": cmd(16, 0, 60000, 30000),
        "STOP": cmd(0, 0, 0, 0),
        "F6": b["F6"].resolve(),
        "allocated": b["allocated"],
        "sparse_copy": b["sparse_copy"],
    }
    exec(compile(src, "p4-guest-sim08", "exec"), space)  # noqa: S102 - pinned B05 lab driver


if __name__ == "__main__":
    main()
