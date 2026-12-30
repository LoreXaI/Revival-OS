"""SCHED-00. Extend the pinned host fixture in memory; no device operations."""
import hashlib
from pathlib import Path
import shutil
import sys
import tempfile


# Appended only to the fixture's exercise() after its synthetic RAID setup.
SCENARIO = r'''
    settings_for(raid_check_enabled="true", raid_check_day="5", raid_check_hour="3")
    clock("2027-06-05T02:49:00")
    assert tick()["reason"] == "clock"
    assert tick()["status"] == "idle"
    assert tick()["status"] == "idle"
    counters = work / "windows"
    window = work / "sample-window"
    window.write_text(window.read_text() + f"echo 1 >> '{counters}'\n")
    rows = []

    def step(event, expected, reason=None, samples=1, **args):
        def count():
            return len(counters.read_text().splitlines()) if counters.exists() else 0
        start = count()
        offset = len(read_lines())
        observed = tick(**args)
        delta = count() - start
        row = dict(event=event, status=observed["status"], reason=observed["reason"],
                   action=(md / "sync_action").read_text().strip(),
                   load_windows=delta, smart_probes=len([s for s in read_lines()[offset:]
                                                         if not s.startswith("sync")]))
        assert (row["status"], row["reason"], delta) == (expected, reason, samples), row
        rows.append(row)
        return observed

    write(work / "busy-cpu", "")
    step("cpu_80_percent", "deferred", "load")
    write(work / "network-plan", "eth0 rx 4194404\n")
    step("network_plus_4_MiB", "deferred", "network")
    write(work / "sdb-mode", "standby\n")
    step("standby", "deferred", "standby")
    write(work / "sdb-mode", "passed\n")
    step("eligible", "deferred", "settling")
    active = step("eligible_after_300_s", "running")
    assert active["job"] == "raid-check"
    # Change current observations AND arm a load spike if a new window opens.
    write(first / "stat", "20 0 200 0 40 0 400 0 1 1999 3999\n")
    write(work / "proc/stat", "cpu 200000 0 0 5000 0 0 0 0 0 0\n")
    write(work / "sys/class/net/eth0/statistics/rx_bytes", "10485760000\n")
    write(work / "busy-cpu", "")
    write(work / "network-plan", "eth0 rx 10590000000\n")
    step("late_demand", "running", samples=0)
    assert rows[-1]["action"] == "check"
    assert (work / "busy-cpu").exists() and (work / "network-plan").exists()
    identity = runtime / "md-owner"
    valid = identity.read_text()
    write(identity, "unrelated check\n")
    write(gate, f"v1 {uptime + 300} 1 1 1 0 0\n")
    step("protection_unknown_owner", "deferred", "storage_protection", 0)
    assert rows[-1]["action"] == "check"
    write(identity, valid)
    write(gate, f"v1 {uptime + 300} 1 1 1 0 0\n")
    final = step("protection_known_owner", "idle", samples=0)
    attempt = job(final, "raid-check")
    assert attempt["state"] == "retry_wait" and attempt["last_attempt"]["result"] == "interrupted"
    assert rows[-1]["action"] == "idle" and attempt["next_retry"] - wall == 1800
    print(json.dumps({"scope": "host-fixture", "rows": rows, "retry_s": 1800}, indent=2))
'''


if __name__ == "__main__":
    if not __debug__ or len(sys.argv) != 2 or not shutil.which("busybox"):
        raise SystemExit("python3 -B policy.py REPO   (BusyBox required, assertions enabled)")
    root = Path(sys.argv[1]) / "buildroot/full-system/storage-maintenance"
    fixture = root / "test-scheduler.py"
    for path, digest in (
        (fixture, "c22fa461be80dd4326d2d1d46c07d1570472a0d4f3cb547e0c1b308fb25c1107"),
        (root / "revival-storage-maintenance",
         "b4071c878f4371f4664af9a97d1a3ff183aa0ab9ac6001dd25a53766ca440b44"),
    ):
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise SystemExit(f"source mismatch: {path.name}")
    # Reuse the scheduler and every stub verbatim. Replace only the test cases
    # after initialization of the synthetic primary's mock sysfs and owner.
    prefix = fixture.read_text().split("\n    if volume_tests:\n", 1)[0]
    assert prefix.endswith('    write(md / "uuid", uuid + "\\n")')
    ns = {"__file__": str(fixture), "__name__": "fixture"}
    exec(compile(prefix + SCENARIO, "scheduler-fixture", "exec"), ns)
    with tempfile.TemporaryDirectory(prefix="sched00-") as directory:
        ns["exercise"](Path(directory), shutil.which("busybox"))
