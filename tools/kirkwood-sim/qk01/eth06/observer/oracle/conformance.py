# SPDX-License-Identifier: GPL-3.0-or-later
"""Run the historical and explicit-error listener checks on fictitious masters."""
from pathlib import Path
import tempfile
import json
import shutil
import subprocess as sp
import sys

HERE=Path(__file__).resolve().parent


def explicit(text):
    """Only for the synthetic shell. Do not silently relax an unreadable FD."""
    fixes=[
      ('test "$(readlink ./mock/proc/$lp/exe)" = "$3"',
       'test "$(readlink ./mock/proc/$lp/exe)" = "$3" || exit 1'),
      ("}' ./mock/proc/net/tcp)", "}' ./mock/proc/net/tcp) || exit 1"),
      ('if test "$(readlink "$fd" 2>/dev/null || :)" = "socket:[$inode]";',
       'target=$(readlink "$fd") || exit 1\n        if test "$target" = "socket:[$inode]";'),
      ('test "$found" = yes', 'test "$found" = yes || exit 1'),
      ("}' ./mock/proc/$lp/stat)", "}' ./mock/proc/$lp/stat) || exit 1")]
    for old,new in fixes:
        if text.count(old)!=1:
            raise ValueError(old)
        text=text.replace(old,new)
    return text


def run(argv):
    res={}
    for fault in ("good","first_fd","second_fd","exe","duplicate","raiding","thermal","carrier"):
        with tempfile.TemporaryDirectory() as name:
            path=Path(name)
            shutil.copyfile(HERE/"gate.sh",path/"gate.sh")
            sp.run(["/bin/sh",HERE/"setup.sh"],cwd=path,check=True)
            tree=path/"mock"
            if fault in ("first_fd","second_fd","exe"):
                master="12345" if fault=="second_fd" else "2061"
                target=tree/"proc"/master/("exe" if fault=="exe" else "fd/25")
                target.unlink()
                target.symlink_to("socket:[99]")
            if fault=="duplicate":
                tcp=tree/"proc/net/tcp"
                tcp.write_text(tcp.read_text()+tcp.read_text().splitlines()[0]+"\n")
            for tag,source in (("raiding","sys/block/md0/md/sync_action"),
                               ("thermal","run/thermal"),("carrier","sys/class/net/eth0/carrier")):
                if fault==tag:
                    (tree/source).write_text("0\n")
            row=res[fault]={}
            for variant in ("cat","read"):
                text=(HERE/f"health-{variant}.sh").read_text()
                for kind,body in ((variant,text),(variant+"_explicit",explicit(text))):
                    proc=sp.run([*argv,"-c",body],input=b"1\n",capture_output=True,timeout=10,
                                cwd=path,env={"PATH":"/usr/bin:/bin","LC_ALL":"C"})
                    ok=proc.returncode==0 and proc.stdout.endswith(
                        b" passed,good,10 passed,good,20 obs=3210.50,-,0,0,0\n")
                    row[kind]=dict(rc=proc.returncode,accepted=ok)
                    if kind.endswith("_explicit") and (ok!=(fault=="good") or
                                 (not ok and (proc.returncode==0 or b"fail=" not in proc.stdout))):
                        raise ValueError((fault,kind))
    return dict(schema="eth06-observer-listener-fixture-v1",physical=False,fit_allowed=False,results=res)


if __name__=="__main__":
    print(json.dumps(run(sys.argv[1:] or ["/usr/bin/busybox","ash"]),sort_keys=True,indent=2))
