# SPDX-License-Identifier: GPL-3.0-or-later
"""Two persistent fixture processes, real host scheduler and pinned decoders."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import subprocess as sp
import sys
import tempfile
import threading
import time

from channels import load, bind_pair, check_timing
HERE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(HERE/"health"), str(HERE/"listener")]
import fixture
import listener_fixture as listeners


@contextmanager
def tree():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        listeners.create_listener(root)
        fixture.create_health(root)
        listeners.process(root,408,"irq",408,1001,"/run/test/irq")
        (root/"proc/self").symlink_to("408")
        (root/"proc/interrupts").write_text(" CPU0\n 30: 190 orion  11 Level     eth0\n")
        with fixture.locked(root):
            yield root


def commands(root, prefix):
    return {"health":[*prefix,*fixture.args(root)],
            "irq":[*prefix,"irq","30",fixture.digest(root)]}


def fail(path):
    path.unlink()


def exercise(monitor, quiet, prefix, fault):
    records, anchors = {}, {}
    watching = bind_pair(monitor,quiet,anchors)
    stop, finish = threading.Event(),threading.Event()
    with tree() as root:
        cmds=commands(root,prefix)
        key=fixture.digest(root)
        if fault == "identity":
            key="0"*64
        def observe(role):
            baseline=monitor["Sample"].parse("3210.00,189,0,0,0","irq")
            def save(rows,rc):
                records[role]=rows,rc
            return watching(cmds[role],role,key,baseline,stop,save,lambda p:p.kill())
        # Only the test driver advances the synthetic uptime, independently
        # of samples. Atomic file replacement avoids transient short reads.
        def clock():
            start=time.monotonic()
            while not finish.wait(.04):
                p=root/"proc/.tick"
                p.write_text(f"{3210.50+time.monotonic()-start:.2f} 25.11\n")
                p.replace(root/"proc/uptime")
        timer=threading.Thread(target=clock)
        timer.start()
        previous=Path.cwd()
        # The IRQ fixture uses relative paths. Supply cwd in Popen via a
        # private binding below, never change the process-wide cwd in threads.
        def popen(*args,**kwargs):
            return sp.Popen(*args,cwd=root,**kwargs)
        from types import SimpleNamespace
        shim=SimpleNamespace(Popen=popen, PIPE=sp.PIPE, DEVNULL=sp.DEVNULL,
                             TimeoutExpired=sp.TimeoutExpired)
        watching=contextmanager(quiet["bind"](watching.__wrapped__,subprocess=shim))
        try:
            with observe("health"),observe("irq"):
                assert anchors == {"health":(407,1000), "irq":(408,1001)}
                if fault=="irq":
                    fail(root/"proc/interrupts")
                if fault=="health":
                    fail(root/"sys/class/net/eth0/carrier")
                if fault=="none":
                    assert not stop.wait(4.5)
                else:
                    assert stop.wait(10)
        except RuntimeError:
            assert fault!="none" and stop.is_set()
        finally:
            finish.set()
            timer.join()
        assert previous==Path.cwd()
        if fault=="identity":
            assert records["health"][0][0]["failure"]=="identity-mismatch"
            return "identity-mismatch"
        assert set(records)=={"health","irq"}
        for role,(rows,rc) in records.items():
            samples=check_timing(rows,monitor["TIMINGS"][role][0])
            assert len(samples)>=(2 if role=="irq" else 1)
            if role==fault:
                reason={"health":"remote-carrier","irq":"remote-interrupts"}[role]
                assert rc==1 and rows[-1]["failure"]==reason,rows
            else:
                assert not rc and len(samples)==len(rows)
        if fault=="none":
            assert not stop.is_set()
            # Both guards supplied a sample strictly after the admission
            # bracket. The synthetic window is not a production workload.
            start=records["irq"][0][1]["host_reply_s"]
            for role,(rows,_) in records.items():
                assert rows[-1]["host_send_s"]>start+1
            return "both-post"
        assert stop.is_set()
        return reason


def fixed_work(prefix,trace):
    with tree() as root:
        for role,cmd in commands(root,prefix).items():
            out=root/(role+".trace")
            if trace:
                cmd=["strace","-f","-qq","-e","trace=clone,clone3,fork,vfork","-o",out,*cmd]
            n=12 if role=="health" else 48
            events=b"".join(f"{i}\n".encode() for i in range(1,n+1))
            p=sp.run(cmd,input=events,capture_output=True,cwd=root,timeout=12)
            rows=p.stdout.splitlines()
            assert p.returncode==0 and len(rows)==n and not p.stderr,(role,p.returncode,rows[:2],p.stderr[:100])
            for seq,row in enumerate(rows,1):
                anchor=b"a=407,1000 " if role=="health" else b"a=408,1001 "
                fields=" passed,good,10 passed,good,20" if role=="health" else ""
                irq="-" if role=="health" else "190"
                frame=f"{seq} {fixture.digest(root)}{fields} obs=3210.50,{irq},0,0,0".encode()
                assert row==((anchor if seq==1 else b"")+frame)
            if trace:
                assert not out.read_bytes().strip()


def main(argv):
    guard,quiet=load(argv[:2])
    trace=argv[2]=="--trace"
    prefix=argv[3:] if trace else argv[2:]
    assert prefix and Path(prefix[-1]).is_absolute()
    fixed_work(prefix,trace)
    cases=("none","health","irq","identity")
    with ThreadPoolExecutor(max_workers=4) as pool:
        results=list(pool.map(lambda x:exercise(guard,quiet,prefix,x),cases))
    print(json.dumps(dict(schema="eth06-two-processes-v1",physical=False, fit_allowed=False,
                          executable_sha256=hashlib.sha256(Path(prefix[-1]).read_bytes()).hexdigest(),
                          fixed_work={"health":12,"irq":48}, traced_no_fork=trace,
                          outcomes=dict(zip(cases,results))),indent=2,sort_keys=True))


if __name__=="__main__":
    main(sys.argv[1:])
