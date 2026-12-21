# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare shell and binary on one tree, one decoder and two master roles.

This is not a launcher. All substitutions are fixed at build time. The
shell's thermal and process enumeration hooks are deliberately synthetic.
"""
from pathlib import Path
from hashlib import sha256
import json
import shlex
import subprocess as sp
import sys
import tempfile

from dual_test import HERE, fixture, listeners
from channels import load


def render(strict):
    shell=(HERE/"oracle/health-cat.sh").read_bytes()
    sig=(HERE/"protocol/listener-v3.sh").read_bytes()
    assert sha256(shell).hexdigest()=="448976f796ae1754d96cffbb376374c403b5acd7bc30d69d65fe9f59734b32c3"
    assert sha256(sig).hexdigest()=="e8292b5ad806c5da074bb116ce894c359ba66c48436308b9b775c30ab5a3ca39"
    listener=sig.decode().replace("/proc/net/tcp","./mock/proc/net/tcp").replace("master=/proc/","master=./mock/proc/")
    old=shell.decode()
    code=old[:old.index("listener() {")]+listener+old[old.index("prod=$(cat "):]
    for path in (listeners.LIB,listeners.PROD,listeners.PRIVATE):
        assert code.count("./mock"+path)==1
        code=code.replace("./mock"+path,path)
    if strict:
        start=code.index("            BEGIN {",code.index("health=$(awk"))
        end=code.index("        test ",start)
        awk=(HERE/"protocol/active.awk").read_text()
        assert "'" not in awk
        code=code[:start]+awk+"        ' ./mock/run/revival-storage-health/protection-input) || exit 1\n\n"+code[end:]
    lines=code.splitlines()
    for i,line in enumerate(lines):
        if line.startswith(("prod=$(","prod_sig=$(","isolated_sig=$(")):
            lines[i]+=" || exit 1"
    return "\n".join(lines)+"\n"


def mutate(root, case):
    if case=="idle":
        return
    if case=="client":
        with (root/"proc/net/tcp").open("a") as out:
            out.write(listeners.tcp(state="01"))
        return
    if case.startswith("managed-") or case.startswith("private-"):
        master,kind=case.split("-",1)
        p=root/("proc/2061" if master=="managed" else "proc/12345")
        if kind=="exe":
            (p/"exe").unlink()
            (p/"exe").symlink_to("/fixture/other")
        elif kind=="missing":
            (p/"fd/25").unlink()
        elif kind=="invalid-name":
            (p/"fd/030").symlink_to("pipe:[1]")
        elif kind=="wrong-inode":
            (p/"fd/25").unlink()
            (p/"fd/25").symlink_to("socket:[77]")
        else:
            assert kind in ("earlier","later")
            # Lexical order 10 .. 25 .. 3, opposite to numeric order.
            (p/("fd/1" if kind=="earlier" else "fd/3")).touch()
        return
    if case.startswith("pub-"):
        pub,stamp,power={
            "pub-boundary":(2880,1411,"spinning"),
            "pub-ahead":(3211,3100,"spinning"),
            "pub-before-attr":(3200,3201,"spinning"),
            "pub-standby":(3200,3000,"standby"),
        }[case]
        (root/"run/revival-storage-health/protection-input").write_text(
            f"{pub}\n81 x {power} {stamp} x passed good x x\n82 x spinning 2800 x passed good x x\n")
        return
    file,bad={
        "carrier":("sys/class/net/eth0/carrier","0"),
        "degraded":(fixture.MD+"/degraded","1"),
        "gate":("run/revival-storage-protection/gate","v1 2879 0 0 0 0 0"),
        "uuid":(fixture.MD+"/uuid","other"),
        "spurious":("proc/irq/30/spurious","count 0\nunhandled 1\nlast_unhandled 0 ms"),
        "kernel":("sys/kernel/notes","bad"),
        "maintenance":("run/revival-storage-maintenance/active","1"),
        "sync":(fixture.MD+"/sync_action","resync"),
        "expired":("run/revival-storage-health/protection-input",
                   "3205\n81 x spinning 1410 x passed good x x\n82 x spinning 3190 x passed good x x"),
        "stale-header":("run/revival-storage-health/protection-input",
                       "2879\n81 x spinning 2870 x passed good x x\n82 x spinning 2850 x passed good x x"),
    }[case]
    (root/file).write_text(bad+"\n")


def replay(shell,reader,decoder):
    monitor,quiet=decoder
    previous,script=render(False),render(True)
    if "-L" in shell:
        preamble="".join(f'{name}() {{ {shlex.join(shell[:-1])} {name} "$@"; }}\n'
                         for name in ("grep","cat","awk","stat","readlink","tr","cut","sha256sum"))
        previous,script=preamble+previous,preamble+script
    cases=["idle","carrier","degraded","gate","uuid","spurious","kernel",
           "maintenance","sync","expired","stale-header","client"]
    cases.extend(("pub-boundary","pub-ahead","pub-before-attr","pub-standby"))
    cases.extend(role+"-"+kind for role in ("managed","private")
                 for kind in ("exe","missing","invalid-name","wrong-inode","earlier","later"))
    report={}
    for case in cases:
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()/"mock"
            listeners.create_listener(root)
            fixture.create_health(root)
            (root/"run/thermal").write_text("ready\n")
            (root/"run/smbd").write_text("2061 2062\n")
            (root/"run/revival-lab-smb").write_text("12345 12346\n")
            (root.parent/"gate.sh").write_bytes((HERE/"oracle/gate.sh").read_bytes())
            key=fixture.digest(root)
            mutate(root,case)
            def run(cmd):
                proc=sp.run(cmd,input=b"1\n",capture_output=True,timeout=12,cwd=root.parent)
                assert proc.returncode in (0,1), (case,proc.returncode)
                assert proc.stdout.endswith(b"\n") and proc.stdout.count(b"\n")==1, (case,proc.stdout)
                receive=quiet["decoder"](monitor["decode"],{})
                baseline=monitor["Sample"].parse("3200.00,10,0,0,0","irq")
                try:
                    _,row=receive(proc.stdout[:-1],"health",1,key,baseline,None)
                    passed=not proc.returncode and "failure" not in row
                except ValueError as exc:
                    assert str(exc)=="spinning only"
                    passed=False
                return passed,proc.stdout
            with fixture.locked(root):
                if case=="stale-header":
                    assert run([*shell,"-c",previous])[0]
                a,sa=run([*shell,"-c",script])
                b,sb=run([*reader,*fixture.args(root)[:-1],"1024"])
            expected=case in ("idle","managed-later","private-later","pub-boundary")
            assert b==expected and a==expected,(case,a,b,sa,sb)
            if expected:
                assert sa==sb
            report[case]={"shell":a,"c":b,"same_frame":sa==sb}
    return report


if __name__=="__main__":
    monitor=load(sys.argv[1:3])
    pos=sys.argv.index("--")
    shell,reader=sys.argv[3:pos],sys.argv[pos+1:]
    assert shell and reader and Path(reader[-1]).is_absolute()
    print(json.dumps(replay(shell,reader,monitor),indent=2,sort_keys=True))
