# SPDX-License-Identifier: GPL-3.0-or-later
"""One controlled ash process per sample. No read of host procfs or sysfs."""
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess as sp
import sys
import tempfile
sys.path.insert(0,str(Path(__file__).resolve().parents[3]))
from eth06.fork_fixture import count

HERE=Path(__file__).resolve().parent


def report(argv):
    cases={}
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)
        for f in HERE.glob("*.sh"):
            shutil.copyfile(f,path/f.name)
        sp.run(["/bin/sh","setup.sh"],cwd=path,check=True)
        for n in (1,4,8,16):
            vals={}
            for pid in (2061,12345):
                directory=path/"mock/proc"/str(pid)/"fd"
                for fd in range(10,25):
                    link=directory/str(fd)
                    link.unlink(missing_ok=True)
                    if fd<9+n:
                        link.symlink_to(f"pipe:[{fd}]")
            for variant in ("cat","read"):
                fragment=(path/f"health-{variant}.sh").read_text()
                for cycles in (1,2):
                    command="exec <seq\n"+fragment
                    (path/"seq").write_text("1\n" if cycles==1 else "1\n2\n")
                    out=sp.check_output([*argv,"-c",command],cwd=path,
                                        env={"PATH":"/usr/bin:/bin","LC_ALL":"C"},timeout=10)
                    assert out.startswith(b"a=407,1000 1 ") and out.count(
                        b" passed,good,10 passed,good,20 obs=3210.50,-,0,0,0\n")==cycles
                    vals[f"{variant}{cycles}"]=count(argv,command,path)
            assert vals["cat1"]-vals["read1"]==11
            assert vals["cat1"]*2==vals["cat2"] and vals["read1"]*2==vals["read2"]
            cases[str(n)]=vals
    return dict(schema="eth06-health-task-fixture-v1",physical=False,fit_allowed=False,
                synthetic_masters=2,children_each=1,fd_visited_per_master=cases,
                historical_tasks=None,cpu_ns=None,
                scripts={p.name:sha256(p.read_bytes()).hexdigest() for p in HERE.glob("*.sh")})


if __name__=="__main__":
    print(json.dumps(report(sys.argv[1:] or ["/usr/bin/busybox","ash"]),sort_keys=True,indent=2))
