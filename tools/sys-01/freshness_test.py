#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""SYS-01. Host fixture, synthetic uptime. Run with Python -B and a local checkout."""
import ast
import fcntl
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

BASE = "cf205050549800bd6593fad9b82eab1fc34fc8c7"
FIXTURE = "52b6cefba4f269fe158e9f316bc10db338472558a7162295314e0b042127409d"
FILES = ["full-system/" + name for name in (
    "test-storage-health.py", "revival-storage-health", "storage-policy/storage-topology.sh",
    "storage-policy/storage-smart.sh", "storage-policy/storage-smart-decode.awk",
    "storage-policy/storage-smart-history.awk",
)] + ["thermal-autonomy/stable/fan-policy.sh", "thermal-autonomy/stable/fan-sensors.sh"]


def fixture(repo, tmp):
    digests = {}
    for rel in FILES:
        content = subprocess.check_output(["git", "-C", repo, "show", f"{BASE}:buildroot/{rel}"])
        digests[rel] = hashlib.sha256(content).hexdigest()
        target = tmp / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
    assert digests[FILES[0]] == FIXTURE
    # Keep upstream setup through the first valid UUID, plus its two helpers.
    script = tmp / FILES[0]
    tree = ast.parse(script.read_text())
    fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "exercise")
    start = next(i for i, n in enumerate(fn.body) if isinstance(n, ast.Expr)
                 and isinstance(n.value, ast.Call)
                 and any(isinstance(v, ast.Constant) and v.value == "warning\n" for v in n.value.args))
    helpers = [n for n in fn.body if isinstance(n, ast.FunctionDef)
               and n.name in ("array_reads", "fan_request")]
    fn.body = fn.body[:start] + helpers + ast.parse("return sample, command_log, array_reads, fan_request").body
    ns = {"__file__": str(script), "__name__": "fixture"}
    exec(compile(tree, script.name, "exec"), ns)
    return ns["exercise"], ns["write"], digests


def exercise(work, setup, write):
    sample, calls, array_reads, fan = setup(work, shutil.which("busybox"))
    runtime = work / "run/revival-storage-health"
    shutil.rmtree(runtime)
    write(work / "interval", "30\n")
    write(work / "verified", "")
    array_reads(50)
    rows = []

    def step(t, stamp, probes, action="thermal", *, state="not-due", target="high", lock=None,
             age="fresh", timer=0, power="spinning"):
        def pair(value):
            return list(value) if isinstance(value, tuple) else [value, value]

        def counts():
            lines = calls()
            return (len(calls(power=True)), sum(s.startswith("-H ") for s in lines),
                    sum(s.startswith("-s ") for s in lines))

        def published():
            return [(runtime / f).read_bytes() for f in ("status.json", "thermal", "protection-input")]

        before = counts()
        if lock:
            previous = published()
            with lock.open("a") as out:
                fcntl.flock(out, fcntl.LOCK_EX | fcntl.LOCK_NB)
                status = sample(t, action)
            assert published() == previous and counts() == before
        else:
            status = sample(t, action)
            assert status["uptime_seconds"] == t
        disks = status["disks"]
        times = [d["sampled_uptime_seconds"] for d in disks]
        thermal = (runtime / "thermal").read_text().splitlines()
        assert len(disks) == 2 and int(thermal[0]) == status["uptime_seconds"]
        assert [x.split()[5] for x in thermal[1:]] == ["null" if v is None else str(v) for v in times]
        row = dict(t=t, action=action, lock=lock.name if lock else None, stamp=status["uptime_seconds"],
                   times=times, refresh=[d["energy"]["smart_refresh"] for d in disks],
                   power=[d["power_state"] for d in disks],
                   freshness=[d["diagnostics"]["freshness"] for d in disks],
                   calls=[a-b for a, b in zip(counts(), before)], fan=fan(t))
        rows.append(row)
        assert row["times"] == pair(stamp) and row["fan"] == target, row
        assert row["refresh"] == pair(state) and row["freshness"] == pair(age), row
        assert row["power"] == pair(power), row
        nsmart = 0 if lock else pair(state).count("acquired")
        assert row["calls"] == [probes, nsmart, timer], row
        assert row["stamp"] == (613 if lock else t), row
        return row

    # Firmware defaults, SMART configured for 30 min. Distinguish the two actions at t=310.
    step(100, 100, 2, state="acquired")
    step(114, 100, 0, "sample")
    step(115, 100, 2, "sample")
    step(309, 100, 2)
    step(310, 100, 0, "sample")
    step(310, 310, 0, state="acquired")
    step(610, 310, 2, "sample")
    step(611, 310, 0, "sample", target="full")
    step(613, 613, 0, state="acquired")
    for t, target in ((688, "high"), (689, "full")):
        for lock in (runtime / "sample.lock", work / "run/revival-raid-startup.lock"):
            for action in ("sample", "thermal"):
                step(t, 613, 0, action, lock=lock, state="acquired", target=target)
    step(690, 613, 2)
    write(work / "sdc-mode", "standby\n")
    for t in (830, 1050):
        step(t, (t, 613), 2, state=("acquired", "standby"), power=("spinning", "standby"))
    write(work / "sdc-mode", "healthy\n")
    step(1080, (1050, 1080), 2, state=("not-due", "acquired"))

    # Empty cache, verified 30 min native ATA timer, then array I/O handoff.
    shutil.rmtree(runtime)
    write(work / "state/storage-standby", "30\n")
    step(1200, None, 2, state="timer-update", timer=2, target="full", age="unavailable")
    step(1230, 1230, 2, state="acquired")
    step(1550, 1230, 2, state="quiet")
    assert fan(1550, "low") == "medium"
    array_reads(51)
    step(1560, 1230, 0, "sample", target="full")
    step(1635, 1635, 2, state="acquired")
    step(1955, 1635, 2, state="quiet")
    array_reads(52)
    step(1965, 1635, 0, "sample", target="full")
    step(2041, 1635, 2, state="quiet")
    step(3434, 1635, 2, state="quiet")
    step(3435, 1635, 0, state="quiet", age="stale")
    step(3494, 1635, 2, state="quiet", age="stale")
    assert fan(3495) == "full"  # publication still fresh, quiet period over
    step(3495, 3495, 0, state="acquired")

    # Cron alone, default timer, no natural I/O, then a power probe failure.
    shutil.rmtree(runtime)
    (work / "state/storage-standby").unlink()
    step(3600, 3600, 2, "sample", state="acquired")
    step(5399, 3600, 2, "sample", target="full")
    step(5400, 3600, 0, "sample", state="quiet", target="full", age="stale")
    step(25199, 3600, 2, "sample", state="quiet", target="full", age="stale")
    step(25200, 25200, 0, "sample", state="acquired")
    write(work / "sdc-mode", "error\n")
    step(25215, 25200, 2, target="full", state=("not-due", "power-unknown"),
         power=("spinning", "unknown"))
    return rows


if __name__ == "__main__":
    if not __debug__ or len(sys.argv) != 2 or not shutil.which("busybox"):
        raise SystemExit("Required: busybox, git, python3 -B check.py REPO (assertions enabled)")
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        if any(c not in "/._-" and not c.isalnum() for c in str(root)):
            raise SystemExit("TMPDIR must be a simple path for the shell fixture")
        setup, write, digests = fixture(sys.argv[1], root)
        rows = exercise(root / "mock", setup, write)
    print(json.dumps(dict(base=BASE, sha256=digests, rows=rows), sort_keys=True, indent=2))
