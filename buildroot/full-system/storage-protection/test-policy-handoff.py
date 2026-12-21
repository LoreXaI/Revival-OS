#!/usr/bin/env python3
"""Exercise the real policy adapter on scratch paths with a host or ARM validator."""
import fcntl
import os
from pathlib import Path
import shlex
import subprocess as sp
import sys
import tempfile

HERE = Path(__file__).resolve().parent
FIELDS = ("automatic_shutdown", "critical_temperature", "drive_1", "drive_2", "drive_3", "drive_4")


def run(folder, shell, command):
    policy = folder/"storage-protection"
    lock = folder/"runtime/handoff.lock"
    counter = folder/"done"
    platform = (HERE.parent/"config/platform.sh").read_text().replace(
        "state=/var/lib/revival-state", "state="+shlex.quote(str(folder))).replace(
        "/usr/sbin/revival-state require", "true")
    # The unprivileged fixture owner stands in for root only on this tree.
    platform = platform.replace("$3==0 && $4==0", f"$3=={os.getuid()} && $4=={os.getgid()}")
    (folder/"platform").write_text(platform)
    adapter = (HERE/"protection-config").read_text().replace(
        "/usr/libexec/revival/config/platform.sh", shlex.quote(str(folder/"platform"))).replace(
        "/usr/libexec/revival/storage-protection", shlex.quote(str(folder/"tool"))).replace(
        "/run/revival-storage-protection", shlex.quote(str(lock.parent)))
    (folder/"apply").write_text(adapter)
    # Re-open the same inode from evaluate. An inherited lock would block
    # publication. Use a nonblocking check rather than stalling the test.
    tool = folder/"tool"
    tool.write_text(f"""#!/bin/sh
set -eu
if [ "$1" = evaluate ]; then
    {shlex.join(command)} try-lock 8 8>>{shlex.quote(str(lock))}
    echo ok >>{shlex.quote(str(counter))}
    exit 0
fi
exec {shlex.join(command)} "$@"
""")
    tool.chmod(0o700)

    def apply(enabled, rc):
        data = "".join(f"{k}\t{v}\n" for k,v in zip(FIELDS,(enabled,55,"-","-","-","-")))
        p = sp.run([*shell,folder/"apply","apply"],text=True,input=data,
                   capture_output=True,timeout=10)
        assert p.returncode==rc, (p.returncode, p.stderr)
        assert not list(folder.glob(".storage-protection-settings.*"))

    apply("true",0)
    assert policy.read_text()=="v1 true 55 - - - -\n"
    with lock.open("a") as f:
        fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        apply("false",75)
        assert policy.read_text()=="v1 true 55 - - - -\n"
    apply("false",0)
    assert policy.read_text()=="v1 false 55 - - - -\n"
    lock.unlink()
    lock.symlink_to(folder/"absent")
    apply("true",1)
    assert not (folder/"absent").exists()
    assert policy.read_text()=="v1 false 55 - - - -\n"
    assert counter.read_text()=="ok\nok\n"


if __name__=="__main__":
    if not __debug__ or len(sys.argv)<2:
        raise SystemExit("test-policy-handoff.py EVALUATOR_COMMAND ...")
    for shell in (["sh"],["busybox","sh"]):
        with tempfile.TemporaryDirectory() as work:
            run(Path(work),shell,sys.argv[1:])
            print("PASS policy handoff",*shell)
