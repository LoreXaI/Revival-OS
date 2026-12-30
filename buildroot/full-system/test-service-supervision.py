#!/usr/bin/env python3
"""Exercise recovery budgets and shutdown interlocks with synthetic service commands."""

from pathlib import Path
import subprocess
import time
from tempfile import TemporaryDirectory


HERE = Path(__file__).resolve().parent


def execute(*args, code=0):
    response = subprocess.run(["busybox", "sh", *args], capture_output=True, text=True, timeout=5)
    assert response.returncode == code, response
    return response.stdout


def fixture_script(source, destination, replacements):
    for original, value in replacements.items():
        source = source.replace(original, str(value))
    destination.write_text(source)
    destination.chmod(0o700)


with TemporaryDirectory(prefix="revival-service-supervision-") as temporary:
    fixture = Path(temporary)
    runtime = fixture / "runtime"
    runtime.mkdir(mode=0o755)
    # Match the boot-time directory even when the test runner uses umask 077.
    # TemporaryDirectory keeps its enclosing directory private.
    runtime.chmod(0o755)
    service = fixture / "smb"
    service.mkdir(mode=0o700)
    helper = fixture / "recovery"
    fixture_script((HERE / "service-recovery.sh").read_text(), helper,
                   {"/run/revival-supervision": runtime})
    command = fixture / "claim"
    command.write_text(
        f'runtime="{service}"\n. "{helper}"\n'
        'case "$1" in arm) recovery_arm read-write;; skip) recovery_disarm;; '
        'claim) recovery_claim "$2";; esac\n'
    )
    execute(command, "claim", "read-write", code=3)
    execute(command, "arm")
    execute(command, "claim", "read-only", code=3)
    for _ in range(3):
        execute(command, "claim", "read-write")
    execute(command, "claim", "read-write", code=4)
    execute(command, "skip")
    execute(command, "claim", "read-write", code=3)

    md = fixture / "md"
    executable_paths = {
        "/usr/sbin/revival-smb": fixture / "smb-command",
        "/usr/sbin/revival-nfs": fixture / "nfs-command",
        "/etc/init.d/S53revival-rtorrent": fixture / "rtorrent-command",
        "/etc/init.d/S55revival-observer": fixture / "observer-command",
    }
    call_log = fixture / "calls"
    for name, mode in (
        ("smb-command-read-write", "read-write"), ("nfs-command-read-only", "read-only"),
        ("rtorrent-command", "managed"), ("observer-command", "managed"),
    ):
        executable = fixture / name
        executable.write_text(
            "#!/bin/sh\n"
            'test "$#" -eq 1 && test "$1" = recover || exit 1\n'
            f'printf "%s\\n" "{name}" >> "{call_log}"\n'
            f'exit "$(cat "{fixture / (name + ".code")}")"\n'
        )
        executable.chmod(0o700)
        (fixture / (name + ".code")).write_text("10\n")
    (fixture / "no-log").write_text("#!/bin/sh\nexit 0\n")
    (fixture / "no-log").chmod(0o700)
    for directory, mode in (("nfs", "read-only"), ("rtorrent", "managed"), ("observer", "managed")):
        (fixture / directory).mkdir(mode=0o700)
        (fixture / directory / "recovery-intent").write_text(mode + "\n")
    execute(command, "arm")
    protection = fixture / "protection"
    protection.mkdir()
    drain = fixture / "drain"
    drain.write_text('#!/bin/sh\nset -eu\ntest "$*" = drain\n'
                     'test ! -e /proc/$$/fd/8 && test ! -e /proc/$$/fd/9 || exit 1\n'
                     f'touch "{protection}/drained"\n')
    drain.chmod(0o700)
    (fixture / "guard").write_text("storage_guard() { protect_fresh=1 protect_token=current protect_shutdown=0; }\n"
                                   "storage_guard_same() { [ \"$1\" = current ]; }\n")
    script = fixture / "supervisor"
    fixture_script(
        (HERE / "revival-supervise").read_text(), script,
        {
            "/run/revival-supervision": runtime,
            "/sys/class/block/md0/md": md,
            "/usr/libexec/revival/storage-protection": drain,
            "/run/revival-storage-protection": protection,
            "/usr/lib/revival/storage-protection.sh": fixture / "guard",
            "/run/revival-smb/": str(service) + "/",
            "/run/revival-nfs-read-only/": str(fixture / "nfs") + "/",
            "/run/revival-rtorrent/": str(fixture / "rtorrent") + "/",
            "/run/revival-observer-service/": str(fixture / "observer") + "/",
            '"$(id -u)"': "0",
            "$3==0 && $4==0": f"$3=={runtime.stat().st_uid} && $4=={runtime.stat().st_gid}",
            "logger -t": f'"{fixture / "no-log"}" -t',
        } | executable_paths,
    )
    md.mkdir()
    (md / "level").write_text("raid1\n")
    (md / "degraded").write_text("1\n")
    (md / "sync_action").write_text("idle\n")
    execute(script, "check")
    assert execute(script, "status") == "mode=normal\nraid=degraded\nobserver=retry-started\n"
    assert call_log.read_text().splitlines() == ["observer-command"]
    call_log.unlink()
    (protection / "pending").touch()
    execute(script, "maintenance")
    assert execute(script, "status") == "mode=maintenance\nraid=degraded\n"
    execute(command, "claim", "read-write", code=3)
    assert not call_log.exists()
    (md / "degraded").write_text("0\n")
    (md / "sync_action").write_text("check\n")
    (md / "mismatch_cnt").write_text("0\n")
    assert not (protection / "drained").exists()
    execute(script, "resume")
    for _ in range(100):
        if (protection / "drained").exists():
            break
        time.sleep(.01)
    assert (protection / "drained").exists()
    (protection / "pending").unlink()
    assert execute(script, "status") == "mode=normal\nraid=checking\nobserver=retry-started\n"
    assert call_log.read_text().splitlines() == ["observer-command"]
    call_log.unlink()
    (md / "mismatch_cnt").write_text("8\n")
    execute(script, "check")
    assert execute(script, "status") == "mode=normal\nraid=busy\nobserver=retry-started\n"
    assert call_log.read_text().splitlines() == ["observer-command"]
    call_log.unlink()
    (md / "sync_action").write_text("recover\n")
    execute(script, "check")
    assert execute(script, "status") == "mode=normal\nraid=busy\nobserver=retry-started\n"
    assert call_log.read_text().splitlines() == ["observer-command"]
    call_log.unlink()
    (md / "sync_action").write_text("idle\n")
    (fixture / "smb-command-read-write.code").write_text("4\n")
    (fixture / "observer-command.code").write_text("3\n")
    (fixture / "rtorrent-command.code").write_text("1\n")
    execute(script, "resume")
    assert execute(script, "status") == (
        "mode=normal\nraid=healthy\nsmb=exhausted\nnfs=retry-started\nrtorrent=retry-failed\n"
    )
    assert set(call_log.read_text().splitlines()) == {
        "smb-command-read-write", "nfs-command-read-only", "rtorrent-command", "observer-command"
    }
    call_log.unlink()
    execute(script, "quiesce")
    assert execute(script, "status") == "mode=shutdown\nraid=healthy\n"
    execute(command, "claim", "read-write", code=3)
    execute(script, "resume", code=1)
    assert not call_log.exists()

    init_stat = fixture / "init-stat"
    watchdog_policy = fixture / "watchdog-policy"
    fixture_script(
        (HERE / "revival-watchdog-policy").read_text(), watchdog_policy,
        {"/run/revival-supervision": runtime, "/proc/1/stat": init_stat},
    )
    assert execute(watchdog_policy) == "disarm shutdown\n"
    (runtime / "shutdown").unlink()
    assert execute(watchdog_policy) == "hold init-unavailable\n"
    init_stat.write_text("1 (init ) name) S 0 0\n")
    assert execute(watchdog_policy) == "feed operational\n"
    execute(script, "maintenance")
    assert execute(watchdog_policy) == "disarm maintenance\n"
    execute(script, "resume")
    init_stat.write_text("1 (init) D 0 0\n")
    assert execute(watchdog_policy) == "hold init-state\n"

print("PASS restart budget, intentional stop, RAID check and recovery holds, maintenance, shutdown and outcomes")
print("PASS watchdog policy distinguishes live init, unavailable init, maintenance and orderly shutdown")
