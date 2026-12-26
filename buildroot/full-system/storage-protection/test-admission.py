#!/usr/bin/env python3
"""Exercise the acquisition snapshot and a delayed revalidation, without services."""
import os
from pathlib import Path
import subprocess as sp
from tempfile import TemporaryDirectory
import time

here = Path(__file__).resolve().parent
uid, gid = os.geteuid(), os.getegid()
with TemporaryDirectory() as work:
    root = Path(work)
    readers = []
    code = (here / "admission.h").read_text().replace("/run/revival-storage-protection", work)
    code = code.replace(".st_uid==0", ".st_uid==geteuid()").replace(".st_gid==0", ".st_gid==getegid()")
    code += """
int main(int argc, char **argv) {
    (void)argv;
    struct revival_ticket t;
    if (!revival_permit(&t)) return 1;
    if (argc==1) return 0;
    puts("ready"); fflush(stdout);
    if (getchar()!='x') return 2;
    return revival_revalidate(&t) ? 0 : 1;
}
"""
    for compiler, lang in (("cc", "c"), ("c++", "c++")):
        exe = root / lang
        sp.run([compiler,"-x",lang,"-Wall","-Wextra","-Werror","-","-o",exe],
               input=code,text=True,check=True)
        readers.append([exe])
    shim = (here/"storage-protection.sh").read_text().replace("/run/revival-storage-protection",work)
    shim = shim.replace("0:0:1:644",f"{uid}:{gid}:1:644")
    readers.append(["busybox","sh","-c",shim+"""
storage_guard && [ "$protect_fresh:$protect_p2p:$protect_capacity:$protect_shutdown" = 1:0:0:0 ] || exit 1
[ "$#" = 0 ] && exit 0
echo ready
read -r go && [ "$go" = x ] && storage_guard_same "$protect_token" || exit 1
""","ash"])

    stamp = int(time.clock_gettime(time.CLOCK_BOOTTIME))
    def publish(rev=1, pause=0, last=0, when=stamp):
        gate, proof = root/"gate", root/"gate-proof"
        bits = f"{when} {pause} 0 0 0 0"
        for path in (gate,proof):
            data = (f"v1 {bits}" if path==gate else
                    f"v1 {rev} {gate.stat().st_ino} {bits} {last} 0 0 0 0")
            tmp = root/"next"
            tmp.write_text(data+"\n")
            tmp.chmod(0o644)
            tmp.replace(path)

    def verify(expected):
        for reader in readers:
            assert sp.run(reader,timeout=3).returncode == expected, reader[0]

    verify(1)
    publish()
    verify(0)
    for marker in ("pending","overflow"):
        (root/marker).touch()
        verify(1)
        (root/marker).unlink()
    publish(2,1,2)
    verify(1)
    publish(3,0,2)
    verify(0)
    for when in (stamp-400,stamp+400):
        publish(4,when=when)
        verify(1)
    publish(5)
    (root/"gate-proof").chmod(0o666)
    verify(1)
    publish(6)
    with (root/"gate-proof").open("a") as out:
        out.write("extra\n")
    verify(1)
    for reader in readers:
        for change in ("stable","republish","aba","pending","overflow","missing"):
            publish()
            with sp.Popen(reader+["wait"],stdin=sp.PIPE,stdout=sp.PIPE,text=True) as child:
                assert child.stdout.readline()=="ready\n"
                if change=="aba":
                    publish(2,1,2)
                    publish(3,0,2)
                if change=="republish": publish(2)
                if change in ("pending","overflow"): (root/change).touch()
                if change=="missing": (root/"gate-proof").unlink()
                child.communicate("x\n",timeout=3)
                assert child.returncode==int(change!="stable"),(reader[0],change)
                if change in ("pending","overflow"): (root/change).unlink()
print("PASS C, C++ and ash acquisition holds and 18 delayed revalidations")
