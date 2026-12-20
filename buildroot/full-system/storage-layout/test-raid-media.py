#!/usr/bin/env python3
"""Exercise delayed Media startup with isolated lock files and stub app data."""
import fcntl
import os
from pathlib import Path
import runpy
import subprocess
import tempfile

here = Path(__file__).resolve().parent
code = runpy.run_path(str(here / "test-raid-boot.py"))["CODE"]
media = (here.parents[2] / "apps/media/revival-media").read_text()
dispatch = media[media.index('case "$#:${1:-}" in\n    2:resume-volume'):]
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    env = dict(os.environ, fixture=tmp)
    worker = root / "S54revival-media"
    worker.write_text("""#!/bin/sh
set -eu
run=$fixture
policy_directory() { return 0; }
app_version() { echo 1.0; }
die() { exit "$1"; }
setting_values() {
    [ ! -e "$fixture/error" ] || exit 4
    enabled=true autostart=true library_root=/srv/revival/data
    if [ -e "$fixture/other" ]; then library_root=/other; fi
}
running() { return 1; }
start() {
    exec 6>"$fixture/power"
    flock -sn 6 || exit 3
    echo started >>"$fixture/log"
}
""" + dispatch.replace('id -u', 'echo 0').replace('/usr/sbin/revival-state require', 'true'))
    worker.chmod(0o700)
    recovery = root / "recovery"
    recovery.write_text((here.parent / "service-recovery.sh").read_text()
                        .replace("/run/revival-supervision", "$fixture"))
    code = (code.replace("/run/revival-raid-write.owner", "$fixture/proof")
            .replace("/run/revival-boot-", "$fixture/")
            .replace("/run/revival-storage-layout-power.lock", "$fixture/power")
            .replace("/etc/init.d/", "$fixture/")
            .replace("/usr/sbin/revival-media", "$fixture/S54revival-media")
            .replace("/usr/lib/revival/storage-protection.sh", "$fixture/protection")
            .replace("/usr/lib/revival/service-recovery.sh", "$fixture/recovery"))

    def call(command, blocked=False):
        result = subprocess.run(["sh", "-ec", code + """
private() { [ -f "$1" ] && [ ! -L "$1" ]; }
""" + command], env=env, capture_output=True, text=True, timeout=3)
        if blocked:
            assert result.returncode == 1 and "cold recovery primary: service_failed" in result.stderr, result
            assert status.read_text() == "service_failed\n"
            assert not queue.exists() and not attempts.exists() and not intent.exists()
        else:
            result.check_returncode()

    queue = root / "primary.clients/services"
    attempts = queue.parent / "recovery-attempts"
    intent = queue.parent / "recovery-intent"
    status = root / "primary.status"
    arm = 'volume=primary; status=$fixture/primary.status; runtime=$fixture/primary.clients; arm_services'
    clients = "main clients primary"
    (root / "proof").write_text("current")
    call(arm)
    (root / "error").touch()
    call(clients)
    assert attempts.read_text().strip() == "1"
    (root / "error").unlink()
    with (root / "manage.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        subprocess.run([worker, "boot"], env=env, check=True, timeout=3)
        call(clients)
        assert queue.exists() and attempts.read_text().strip() == "1"
        assert not (root / "log").exists()
    call(clients)
    assert not queue.exists() and (root / "primary.status").read_text() == "complete\n"
    (root / "other").touch()
    call(arm)
    call(clients)
    assert not queue.exists() and (root / "log").read_text() == "started\n"
    print("PASS Media retry, lock deferral, shared power lock and other volume")

    (root / "other").unlink()
    (root / "log").unlink()
    call(arm)
    for path in (root / "power", queue.parent / "clients.lock"):
        with path.open("w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            call(clients)
            assert queue.exists() and not attempts.exists() and not (root / "log").exists()
    # A queue cannot be inherited by a replacement mount, even on the same path.
    (root / "proof").write_text("replacement")
    call(clients, blocked=True)
    call(arm)
    (root / "proof").unlink()
    call(clients, blocked=True)
    assert not (root / "log").exists()
    print("PASS power and per-volume exclusion, changed and revoked owner")

    (root / "proof").write_text("current")
    (root / "error").touch()
    call(arm)
    for attempt in range(1, 4):
        call(clients)
        assert attempts.read_text().strip() == str(attempt)
        assert queue.read_text() == "S54revival-media\n"
    call(clients, blocked=True)
    (root / "error").unlink()
    assert not (root / "log").exists()
    print("PASS Media initial failure and three failed retries disarm recovery")

    # Use the real gate parser with a fixed uptime and synthetic readings.
    guard = (here.parent / "storage-protection/storage-protection.sh").read_text()
    (root / "protection").write_text(guard.replace("/proc/uptime", "$fixture/uptime")
                                    .replace("/run/revival-storage-protection/gate", "$fixture/gate"))
    (root / "uptime").write_text("1000.00 400.00\n")
    gate = root / "gate"
    services = ["S52revival-smb", "S53revival-nfs", "S53revival-rtorrent", "S54revival-amule"]
    calls = root / "calls"
    for name in services:
        script = root / name
        script.write_text("""#!/bin/sh
set -eu
[ "$1" = start ]
exec 7>"$fixture/power"
flock -sn 7
echo "${0##*/}" >>"$fixture/calls"
[ ! -e "$fixture/fail-${0##*/}" ]
""")
        script.chmod(0o700)
    call(arm)
    for record in ("bad", "v1 1 1 0 0 0 0", "v1 1000 0 0 0 0 1"):
        gate.write_text(record + "\n")
        call(clients)
        assert not calls.exists() and not (root / "log").exists()
        assert queue.exists() and not attempts.exists()

    gate.write_text("v1 1000 1 1 0 0 0\n")
    fail = root / "fail-S53revival-nfs"
    fail.touch()
    call(clients)
    assert calls.read_text().splitlines() == services[:2]
    assert queue.read_text().split() == services[1:] + ["S54revival-media"]
    assert attempts.read_text() == "1\n" and not (root / "log").exists()
    fail.unlink()
    call(clients)
    assert queue.read_text().split() == services[2:] + ["S54revival-media"]
    assert attempts.read_text() == "1\n" and not (root / "log").exists()
    gate.write_text("v1 1000 0 0 0 0 0\n")
    call(clients)
    call(clients)
    assert calls.read_text().splitlines() == services[:2] + services[1:]
    assert (root / "log").read_text() == "started\n"
    assert status.read_text() == "complete\n"
    assert not queue.exists() and not attempts.exists() and not intent.exists()
    print("PASS stale and shutdown gates, P2P and index holds, NFS retry and single Media start")
