#!/usr/bin/env python3
"""Exercise the actual service protection script with isolated service stubs."""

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
    can-poweroff) test -e '{root}/power-allowed' ;;
    protective-poweroff) echo simulated-shutdown >>'{root}/log' ;;
esac
""")
    guard = (SOURCE / "storage-protection.sh").read_text().replace(
        "/run/revival-storage-protection/gate", str(runtime / "gate")
    ).replace("/proc/uptime", str(root / "uptime"))
    (root / "guard.sh").write_text(guard)
    source = (SOURCE / "storage-protection-actions").read_text()
    for before, after in (
        ("PATH=/usr/sbin", f"PATH={root}:/usr/sbin"),
        ("/run/revival-storage-protection", runtime),
        ("/run/revival-supervision", supervisor),
        ("/var/lib/revival-state", state),
        ("/usr/lib/revival/storage-protection.sh", root / "guard.sh"),
        ("/etc/init.d/S53revival-rtorrent", root / "rtorrent"),
        ("/usr/sbin/revival-amule", root / "amule"),
        ("/usr/sbin/revival-orderly-power", root / "power"),
    ):
        source = source.replace(before, str(after))
    action = root / "actions"
    action.write_text(source)
    action.chmod(0o755)

    def evaluate(flags, stamp=100):
        (runtime / "gate").write_text(f"v1 {stamp} {flags}\n")
        subprocess.run([action], check=True)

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
    evaluate("1 1 1 0 1")
    assert not (runtime / "power-attempt").exists()
    (root / "power-allowed").touch()
    evaluate("1 1 1 0 1")
    for _ in range(20):
        if "simulated-shutdown" in (root / "log").read_text():
            break
        time.sleep(0.05)
    evaluate("1 1 1 0 1")
    assert (root / "log").read_text().count("simulated-shutdown") == 1
    print("PASS isolated service suspension/resume, administrative hold, supported shutdown and one-shot latch")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="revival-protection-actions-") as directory:
        test(Path(directory))
