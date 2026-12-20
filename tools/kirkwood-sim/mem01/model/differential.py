"""Cross-check order, counters, pressure, slow path and delayed ring-slot reclamation."""
from hashlib import sha256
from pathlib import Path
import tempfile
import subprocess
import json
import os
from random import Random
from .pages import Queue


def snapshot(q):
    c = q.c
    return (len(q.ring), len(q.cache), q.ready.count, q.ready.head, q.ready.producer,
            c["map"], c["unmap"], c["sync_cpu"], c["sync_dev"], c["reused"],
            c["ring_full"], c["failures"], c["bulk"], c["publish"], c["ring_get"])


def trial(capacity, limit, reject, plan):
    q = Queue("R2", capacity, 128, 128, True, limit, False, False, 64, reject, 0, 0, 0, 3)
    q.fill(128)
    yield snapshot(q)
    for t,(count,direct) in enumerate(plan,1):
        q.napi_local = bool(direct)
        q.expire(t)
        for _ in range(count):
            q.receive((1500,0,False,False))
        q.expire(t)
        q.fill(min(64,128-len(q.ring)))
        yield snapshot(q)
    q.shutdown()


def run():
    source = Path(__file__).with_name("fixture.c")
    seed = 260013
    rng = Random(seed)
    records,expected = [],[]
    cases = 0
    for capacity in (8,16,31,32,33,64,96,127,128,129,160,256,512):
        for limit in (128,154,2048):
            for reject in (0,5):
                cases += 1
                plan = [(15,0),(31,0),(64,0),(64,1),(3,0),(1,1),(0,1)]
                plan += [(rng.randrange(65),rng.randrange(2)) for _ in range(75)]
                records.append((capacity,limit,reject,len(plan)))
                records.extend(plan)
                expected.extend(trial(capacity,limit,reject,plan))
    raw = "".join(" ".join(map(str,row))+"\n" for row in records).encode()
    with tempfile.TemporaryDirectory() as tmp:
        exe = Path(tmp)/"compare"
        subprocess.run(["cc","-std=c11","-O1","-g","-Wall","-Wextra","-Werror",
                        "-fno-omit-frame-pointer","-no-pie","-fsanitize=address,undefined",
                        str(source),"-o",str(exe)],check=True)
        data = subprocess.check_output([exe],input=raw,timeout=20,
                                      env=dict(os.environ,UBSAN_OPTIONS="halt_on_error=1"))
    for i,(row,line) in enumerate(zip(expected,data.splitlines(),strict=True)):
        got = tuple(map(int,line.split()))
        if row!=got:
            raise RuntimeError(f"snapshot {i} Python={row} C={got}")
    return dict(seed=seed,cases=cases,snapshots=len(expected),fields=len(expected[0]),
                input_sha256=sha256(raw).hexdigest(),output_sha256=sha256(data).hexdigest(),
                fixture_sha256=sha256(source.read_bytes()).hexdigest())


if __name__=="__main__":
    print(json.dumps(run(),sort_keys=True,indent=2))
