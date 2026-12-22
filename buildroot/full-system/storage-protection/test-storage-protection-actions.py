#!/usr/bin/env python3
"""Exercise the actual service protection script with isolated service stubs."""

import fcntl
import os
from pathlib import Path
import subprocess
import tempfile
import time


SOURCE = Path(__file__).resolve().parent


def script(path, contents):
    path.write_text("#!/bin/sh\nset -eu\n" + contents)
    path.chmod(0o755)


def test(root):
    runtime = root / "protection"
    runtime.mkdir()
    supervisor = root / "supervision"
    supervisor.mkdir()
    state = root / "state"
    state.mkdir()
    (root / "uptime").write_text("100.01 0.000\n")
    (root / "rtorrent-running").touch()
    script(root / "id", "echo 0\n")
    script(root / "shared-lock", 'exec flock -s -n -E 75 "$2"\n')
    script(root / "lock", 'exec flock -n -E 75 "$2"\n')
    for name in ("rtorrent", "amule"):
        mode = "managed" if name == "rtorrent" else "running"
        script(root / name, f"""
case "$1" in
    storage-pause) test -e '{root}/{name}-running' || exit 0
        touch '{runtime}/resume-{name}'
        rm -f '{root}/{name}-running'
        echo '{name}-stop' >>'{root}/log' ;;
    storage-resume) test -e '{runtime}/resume-{name}' || exit 0
        touch '{root}/{name}-running'
        rm -f '{runtime}/resume-{name}'
        echo '{name}-start' >>'{root}/log' ;;
esac
""")
    script(root / "power", f"""
case "$1" in
    can-poweroff)
        echo check >>'{root}/checks'
        test -e '{root}/power-allowed'
        # Simulate the publisher changing state during the UART probe.
        if test -x '{root}/change'; then
            flock -xn '{runtime}/handoff.lock' '{root}/change' || exit 1
        fi ;;
    protective-poweroff)
        test "$2" = "$(cat '{runtime}/power-reservation')" || exit 1
        mv '{runtime}/power-reservation' '{runtime}/power-attempt' || exit 1
        echo simulated-shutdown >>'{root}/log' ;;
esac
""")
    guard = (SOURCE / "storage-protection.sh").read_text().replace(
        "/run/revival-storage-protection", str(runtime)
    ).replace("/proc/uptime", str(root / "uptime")).replace(
        "0:0:1:644", f"{os.geteuid()}:{os.getegid()}:1:644")
    (root / "guard.sh").write_text(guard)
    source = (SOURCE / "storage-protection-actions").read_text()
    for before, after in (
        ("PATH=/usr/sbin", f"PATH={root}:/usr/sbin"),
        ("/run/revival-storage-protection", runtime),
        ("/proc/uptime", root / "uptime"),
        ("/run/revival-supervision", supervisor),
        ("/var/lib/revival-state", state),
        ("/usr/libexec/revival/storage-protection try-read-lock", f"{root}/shared-lock try-read-lock"),
        ("/usr/libexec/revival/storage-protection try-lock", f"{root}/lock try-lock"),
        ("/usr/lib/revival/storage-protection.sh", root / "guard.sh"),
        ("/etc/init.d/S53revival-rtorrent", root / "rtorrent"),
        ("/usr/sbin/revival-amule", root / "amule"),
        ("/usr/sbin/revival-orderly-power", root / "power"),
    ):
        source = source.replace(before, str(after))
    action = root / "actions"
    action.write_text(source)
    action.chmod(0o755)

    def evaluate(flags, stamp=100, rc=0):
        gate = runtime / "gate"
        gate.write_text(f"v1 {stamp} {flags}\n")
        proof = runtime / "gate-proof"
        proof.write_text(f"v1 1 {gate.stat().st_ino} {stamp} {flags} {flags}\n")
        gate.chmod(0o644)
        proof.chmod(0o644)
        assert subprocess.run([action], timeout=4).returncode == rc

    evaluate("1 1 1 0 0", stamp=101)
    assert not (root / "log").exists(), "Future gate ignored"
    evaluate("1 1 1 0 0")
    evaluate("1 1 1 0 0")
    assert (root / "log").read_text().splitlines() == ["rtorrent-stop"]
    assert (runtime / "resume-rtorrent").exists() and not (runtime / "resume-amule").exists()
    (state / "storage-layout-hold").touch()
    evaluate("0 0 0 0 0")
    assert not (root / "rtorrent-running").exists()
    (state / "storage-layout-hold").unlink()
    evaluate("0 0 0 0 0")
    assert (root / "log").read_text().splitlines() == ["rtorrent-stop", "rtorrent-start"]
    trigger = "1 1 1 0 1"
    episode, attempt = runtime / "shutdown-episode", runtime / "power-attempt"
    handoff, pending = runtime / "handoff.lock", runtime / "pending"
    checks, change = root / "checks", root / "change"
    handoff.touch()

    def count():
        return (root / "log").read_text().count("simulated-shutdown")

    def confirm(token, expected):
        for _ in range(40):
            if count() >= expected:
                break
            time.sleep(0.025)
        assert count() == expected and attempt.read_bytes() == token

    evaluate(trigger)
    assert not checks.exists()
    for data in (b"", b"0\n", b"-1\n", b"01\n", b"1", b"1\n2", b"1\n\n",
                 b"1 \n", b"1\0\n", b"9223372036854775808\n", b"1"*20+b"\n"):
        episode.write_bytes(data)
        evaluate(trigger)
        assert not checks.exists() and not attempt.exists()
    episode.unlink()
    episode.symlink_to(runtime / "gate")
    evaluate(trigger)
    episode.unlink()
    assert not checks.exists()

    episode.write_bytes(b"4\n")
    evaluate(trigger)
    assert checks.read_text() == "check\n" and not attempt.exists()
    (root / "power-allowed").touch()
    for lock in (runtime / "actions.lock", handoff):
        with lock.open("a") as stream:
            fcntl.flock(stream, fcntl.LOCK_EX)
            evaluate(trigger, rc=75)
    pending.touch()
    evaluate(trigger, rc=75)
    pending.unlink()
    assert checks.read_text() == "check\n" and not attempt.exists()
    evaluate(trigger, stamp=70)
    confirm(b"4\n", 1)
    for stamp in (69, 100):
        evaluate(trigger, stamp)
        confirm(b"4\n", 1)
    (root / "uptime").write_text("450.00 0.000\n")
    evaluate(trigger)
    confirm(b"4\n", 1)
    (root / "uptime").write_text("100.01 0.000\n")
    evaluate(trigger)
    assert checks.read_text() == "check\n"*2
    confirm(b"4\n", 1)

    episode.write_bytes(b"5\n")
    attempt.write_bytes(b"broken\n")
    evaluate(trigger)
    assert checks.read_text() == "check\n"*2
    assert attempt.read_bytes() == b"broken\n"
    attempt.write_bytes(b"4\n")
    for command, path in (
        ("echo 6", episode),
        ("echo broken", episode),
        ("echo 'v1 100 1 1 1 0 0'", runtime / "gate"),
        ("echo 'v1 69 1 1 1 0 1'", runtime / "gate"),
        ("echo queued", pending),
        ("echo hold", supervisor / "maintenance"),
        ("echo shutdown", supervisor / "shutdown"),
    ):
        changed = root / "changed"
        script(change, f"{command} >'{path}'\ntouch '{changed}'\n")
        evaluate(trigger, rc=75 if path == pending else 0)
        assert changed.exists() and path.exists()
        changed.unlink()
        confirm(b"4\n", 1)
        path.unlink()
        episode.write_bytes(b"5\n")
    # Same episode, timestamp, gate inode and bits. A newer evaluation
    # published during the UART probe must not reserve this old request.
    script(change, f"""echo "v1 2 $(stat -c %i '{runtime}/gate') 100 {trigger} 2 2 2 0 2" >'{runtime}/gate-proof'
touch '{changed}'
""")
    evaluate(trigger)
    assert changed.exists()
    confirm(b"4\n", 1)
    change.unlink()

    script(root / "mv", "exit 1\n")
    evaluate(trigger)
    confirm(b"4\n", 1)
    assert not list(runtime.glob(".attempt.*"))
    (root / "mv").unlink()
    episode.write_bytes(b"9223372036854775807\n")
    evaluate(trigger)
    confirm(b"9223372036854775807\n", 2)
    evaluate(trigger)
    evaluate("1 1 1 0 0")
    episode.unlink()
    evaluate("1 1 1 0 0", stamp=69)
    pending.touch()
    evaluate("1 1 1 0 0", rc=75)
    pending.unlink()
    confirm(b"9223372036854775807\n", 2)
    evaluate("1 1 1 0 0")
    assert not attempt.exists()
    print("PASS isolated pause/resume, holds, episode deduplication, expiry, "
          "republish, lock contention, pending queue, token and publication faults")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="revival-protection-actions-") as directory:
        test(Path(directory))
