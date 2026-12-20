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
            .replace("/usr/lib/revival/storage-protection.sh", "$fixture/none")
            .replace("/usr/lib/revival/service-recovery.sh", "$fixture/recovery"))
    def call(command):
        subprocess.run(["sh", "-ec", code + """
private() { [ -f "$1" ]; }
""" + command], env=env, check=True, timeout=3)

    queue = root / "primary.clients/services"
    attempts = queue.parent / "recovery-attempts"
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
