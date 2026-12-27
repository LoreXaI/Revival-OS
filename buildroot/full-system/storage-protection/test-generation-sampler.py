"""Reconcile actual sample/thermal -> C submit -> supervisor drain.
Run under a non-root account from buildroot/full-system/storage-protection.
No system services, devices or privileges are required.
"""
import contextlib
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess as sp
import sys
import tempfile
import time

BB = shutil.which("busybox")
BASE = Path("..").resolve()
assert BB and os.geteuid() and __debug__


def setup(w):
    # Reuse the repository's synthetic RAID and fake storage commands only.
    path = BASE / "test-storage-health.py"
    assert hashlib.sha256(path.read_bytes()).hexdigest() == "c0b513deae894094761d2f8992ac4b748ee8e5329556483e72d954b91284a7fd"
    text = path.read_text()
    init = (text[:text.index('    assert sample(1)')] +
            text[text.index('    write(array / "diskseq"'):text.index('    healthy = sample(20)')])
    init = ''.join(line for line in init.splitlines(True) if not line.startswith("    assert sample("))
    env = {"__file__": str(path)}
    exec(compile(init,str(path),"exec"),env)
    env["exercise"](w,BB)
    write = env["write"]
    write(w/"sys/fs/ext4/md7/errors_count","0\n")
    write(w/"sdc-mode","healthy\n")
    for d in ("sdb", "sdc"):
        (w/"sys/class/block"/d).symlink_to(w/"sys/block"/d)
    write(w/"interval","30\n")
    write(w/"var/lib/revival-state/storage-protection","v1 true 55 - - - -\n")
    write(w/"var/lib/revival-state/raid-startup","configured\n")
    r = w/"run/revival-storage-protection"
    r.mkdir()
    r.chmod(0o755)
    h = w/"run/revival-storage-health"
    h.mkdir()
    (w/"run/revival-supervision").mkdir(mode=0o755)
    (w/"run/revival-supervision").chmod(0o755)
    write(w/"gate.sh", (Path("storage-protection.sh").read_text()
         .replace("/run/revival-storage-protection",str(r))
         .replace("prefix=0:0:1:644",f"prefix={os.geteuid()}:{os.getegid()}:1:644")
         .replace("/proc/uptime",str(w/"proc/uptime"))))
    source = (BASE/"revival-supervise").read_text()
    for before, after in (
            ('"$(id -u)"', '0'),
            ('$3==0 && $4==0', f'$3=={os.geteuid()} && $4=={os.getegid()}'),
            ('/usr/lib/revival/storage-protection.sh', str(w/"gate.sh")),
            ('/usr/libexec/revival/storage-protection-actions', '/bin/false'),
            ('/usr/libexec/revival/storage-protection', str(w/'bin/storage-protection')),
            ('/usr/libexec/revival/storage-raid-boot', '/bin/false'),
            ('/usr/sbin/revival-discovery', str(w/'absent')),
            ('/sys/class/block/md0/md', str(w/'sys/class/block/md7/md')),
            ('/run/revival-', str(w/'run/revival-')),
            ('/var/lib/revival-state', str(w/'var/lib/revival-state')),
            ('logger -t', '/bin/true -t')):
        assert before in source
        source = source.replace(before,after)
    write(w/"supervise",source)
    return r,h


@contextlib.contextmanager
def locked(path):
    with path.open('a') as f:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def case(cmd, replace=False):
    with tempfile.TemporaryDirectory() as name:
        w=Path(name)
        r,h=setup(w)
        env={"PATH":"/usr/bin:/bin","W":name,"BUSYBOX":BB}
        launcher = shlex.join(cmd)
        wrapper=w/"bin/storage-protection"
        wrapper.write_text(f"""#!/bin/sh
set -eu
case "$1" in
 try-lock) exec {launcher} "$@" ;;
 submit) [ ! -e /proc/$$/fd/9 ]; exec {launcher} submit --fixture "$W" ;;
 drain) [ ! -e /proc/$$/fd/8 ] && [ ! -e /proc/$$/fd/9 ] || exit 99
   rc=0; {launcher} drain --fixture "$W" || rc=$?
   echo "$rc" >> "$W/drained"; exit "$rc" ;;
 *) exit 99 ;;
esac
""")
        fake=w/"bin/timeout"
        template=fake.read_text()
        assert "31 (Min/Max" in template
        def invoke(script,action,rc):
            result=sp.run([BB,"sh",w/script,action],env=env,capture_output=True,timeout=10)
            assert result.returncode==rc, (action,rc,result)
        def read(file):
            return json.loads((r/file).read_bytes())
        def acquire(t, temp, action, rc):
            (w/"proc/uptime").write_text(f"{t}.00 0.00\n")
            fake.write_text(template.replace("31 (Min/Max",f"{temp} (Min/Max"))
            invoke("health",action,rc)
        def supervise(expected, action="check"):
            flag=w/"drained"
            assert not flag.exists()
            invoke("supervise",action,0)
            end=time.monotonic()+3
            while not flag.exists() and time.monotonic()<end:
                time.sleep(.02)
            assert flag.read_text()==str(expected)+"\n"
            flag.unlink()

        with locked(h/"sample.lock"):
            acquire(70,60,"thermal",75)
        with locked(w/"run/revival-raid-startup.lock"):
            acquire(80,60,"sample",75)
        assert not any((r/path).exists() for path in ("pending","history","gate","gate-proof"))
        assert not (w/"calls").exists() and not (h/"protection-input").exists()
        with locked(r/"evaluate.lock"):
            acquire(100,60,"thermal",75)
            with locked(w/"run/revival-raid-startup.lock"):
                acquire(130,60,"thermal",75)
            acquire(160,60,"sample",75)
            acquire(161,28,"thermal",75)
            acquire(190,28,"thermal",75)
            snapshots = read("pending")
            frames = [row["input"].splitlines() for row in snapshots]
            assert [int(frame[0]) for frame in frames] == [100,160,161,190]
            timeline = [[line.split()[3:5] for line in frame[1:]] for frame in frames]
            assert timeline == [[[str(t),str(v)]]*2 for t,v in ((100,60),(160,60),(160,60),(190,28))], timeline
            supervise(75)
            assert read("pending")==snapshots and not (r/"history").exists()
        before=(w/"calls").read_bytes()
        if replace:
            (w/"sys/class/block/sdb/diskseq").write_text("90\n")
            (w/"sys/class/block/sdc/diskseq").write_text("91\n")
        invoke("supervise","maintenance",0)
        assert read("pending")==snapshots and not (w/"drained").exists()
        supervise(0,"resume")
        assert (w/"calls").read_bytes()==before
        assert not (r/"pending").exists() and not (r/"shutdown-episode").exists()
        assert (r/"gate").read_text().split()[-1]=="0"
        history=read("history")
        assert history["gate_proof"]==(r/"gate-proof").read_text()
        proof=history["gate_proof"].split()
        assert proof[:3]==["v1",str(history["evaluated_id"]),str((r/"gate").stat().st_ino)]
        assert proof[3:9]==(r/"gate").read_text().split()[1:]
        assert len(proof)==14 and proof[-1]=="0"
        rows=history["receipts"]
        assert [x["id"] for x in rows]==[x["id"] for x in snapshots]
        assert [x["current"] for x in rows]==[False,False,False,True]
        assert [x["disks"] for x in rows]==[0 if replace else 2]*4
        if replace:
            assert "last_confirmed" not in history
        else:
            assert history["last_confirmed"]==rows[2]
            assert [x["mode"] for x in rows]==["paused","shutdown","shutdown","paused"]
        assert not (r/"power-reservation").exists()
        return dict(skips_before_sampling=3,submitted=[x["input_uptime"] for x in rows],
                    observed=timeline, current=[x["current"] for x in rows],
                    modes=[x["mode"] for x in rows],disk_count=[x["disks"] for x in rows],
                    drain_rc=[75,0], extra_smart_on_drain=0, shutdown_gate=False)


if __name__=="__main__":
    if not __debug__ or not os.geteuid() or len(sys.argv)!=4:
        raise SystemExit("use python3 -B test-generation-sampler.py HOST QEMU_ARM ARM as a non-root user")
    host,qemu,arm = sys.argv[1:]
    result={}
    for name,cmd in (("host",[host]),("arm926-user",[qemu,"-cpu","arm926",arm])):
        result[name]=[case(cmd, changed) for changed in (False, True)]
    assert result["host"]==result["arm926-user"]
    print(json.dumps(result,sort_keys=True,indent=2))
