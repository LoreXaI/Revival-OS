#!/usr/bin/env python3
"""Verify orderly shutdown ordering and fail-closed behavior on synthetic mounts."""

import fcntl
import os
from pathlib import Path
import shlex
import subprocess
import threading
import time
from tempfile import TemporaryDirectory


SOURCE = Path(__file__).with_name("revival-orderly-power")
BOOT = "2f14271d-a519-4445-9f84-ee8b15b0265b"
INIT_SCRIPTS = (
    "S46revival-storage-maintenance", "S58revival-supervise", "S55revival-observer", "S53revival-rtorrent",
    "S53revival-nfs", "S52revival-smb", "S50crond", "S43revival-storage-health",
    "S44revival-storage-events",
    "S38revival-raid-read-write", "S37revival-raid-startup", "S36revival-thermal",
)


def install(path, body):
    path.write_text("#!/bin/sh\nset -eu\n" + body)
    path.chmod(0o700)


with TemporaryDirectory(prefix="revival-orderly-power-") as directory:
    root = Path(directory)
    state, data = root / "state", root / "data"
    mountinfo = root / "mountinfo"
    log = root / "calls"
    lcd_log = root / "lcd"
    runtime = root / "run"
    runtime.mkdir(mode=0o700)
    safe = runtime / "safe-poweroff"
    (root / "boot").write_text(BOOT + "\n")
    (root / "ns").touch()
    init = root / "init"
    init.mkdir()
    thermal = root / "thermal"
    thermal.mkdir()
    (root / "block").mkdir()
    assets = {
        "/run/revival-orderly-power": runtime,
        "/run/revival-supervision": root / "supervision",
        "/usr/lib/revival/storage-protection.sh": root / "protection.sh",
        "/usr/libexec/revival/storage-protection": root / "authorize",
        "/proc/self/mountinfo": mountinfo,
        "/proc/self/ns/mnt": root / "ns",
        "/proc/1/ns/mnt": root / "ns",
        "/proc/mdstat": root / "mdstat",
        "/sys/class/block": root / "block",
        "/sys/module/md_mod": root / "md_mod",
        "/proc/swaps": root / "swaps",
        "/proc/fs/nfsd/threads": root / "nfsd-threads",
        "/proc/sys/kernel/random/boot_id": root / "boot",
        "/run/revival-raid-startup.owner": root / "ro-owner",
        "/run/revival-raid-write.owner": root / "rw-owner",
        "/run/revival-storage-layout-power.lock": root / "layout-power-lock",
        "/run/revival-state.lock": root / "state-lock",
        "/run/revival-raid-startup.lock": root / "raid-lock",
        "/run/revival-raid-preview.lock": root / "preview-lock",
        "/run/revival-ts41x-thermal.lock": root / "pic-lock",
        "/run/revival-thermal-startup": root / "thermal-owner",
        "/srv/revival/data": data,
        "/var/lib/revival-state": state,
        "/usr/libexec/revival/chassis/lcd-phase": root / "lcd-phase",
        "/usr/libexec/revival/thermal": thermal,
        "/usr/sbin/revival-state": root / "revival-state",
        "/sbin/reboot": root / "reboot",
        "/etc/init.d/": str(init) + "/",
        'umount "$state"': str(root / "umount") + ' "$state"',
        "synchronize sync": "synchronize " + str(root / "sync"),
        "pidof ": str(root / "pidof") + " ",
        "$(uname -r)": f"$(cat {root}/kernel)",
        "sleep 1 8>&-": str(root / "drain-tick") + " 8>&-",
        "sleep 5 4>&-": ": 4>&-",
        '"$(id -u)"': "0",
        "$3==0 && $4==0": f"$3=={os.geteuid()} && $4=={os.getegid()}",
    }
    source = SOURCE.read_text()
    for before, after in assets.items():
        source = source.replace(before, str(after))
    script = root / "orderly"
    script.write_text(source)

    record = 'printf "%s %s\\n" "${0##*/}" "${1:-}" >> ' + shlex.quote(str(log)) + "\n"
    failure = '[ ! -e "' + str(root) + '/fail-${0##*/}" ] || exit 1\n'
    for name in INIT_SCRIPTS:
        stop = ""
        if name == "S37revival-raid-startup":
            stop = (f'sed -i "\\| {data} |d" "{mountinfo}"\n'
                    f'if [ -f "{root}/mdstat" ]; then printf "unused devices: <none>\\n" >"{root}/mdstat"; fi\n')
        if name == "S50crond":
            stop = f'rm -f "{root}/cron"\n'
        install(init / name, record + 'test "$1" = stop\n' + failure + stop)
    install(root / "revival-state", record + 'test "$1" = require\n' + failure)
    install(root / "umount", record + f'test "$1" = "{state}"\n' + failure +
            f'sed -i "\\| {state} |d" "{mountinfo}"\n')
    install(root / "sync", record + failure)
    install(root / "pidof",
            f'case "$*" in\ncrond) [ -e "{root}/cron" ] ;;\n'
            f'rpcbind) [ -e "{root}/pending-rpc" ] ;;\n*) exit 1 ;;\nesac\n')
    install(root / "drain-tick",
            f'echo tick >>"{root}/drain-ticks"\n'
            f'if [ -e "{root}/drain-rpc" ]; then rm -f "{root}/pending-rpc"; fi\n')
    install(root / "reboot", record + f'test -f "{safe}"\n')
    install(root / "lcd-phase", 'test "$#" = 1\n' +
            f'printf "%s\\n" "$1" >>"{lcd_log}"\nexit 1\n')
    install(thermal / "thermal-checkpoint.sh",
            f'test "$*" = --check-uart && [ ! -e "{root}/fail-uart" ]\n')
    install(thermal / "qcontrol-chassis", record + failure +
            f'test "$*" = "--direct -c {thermal}/qcontrol-fan.lua chassis-poweroff"\n'
            f'test "$(cat "{safe}")" = "{BOOT}"\n'
            f'grep -q "phase=safe-poweroff" "{runtime}/status"\n'
            f'test -d "{root}/preview-lock"\n'
            f'for lock in pic-lock state-lock raid-lock; do ! flock -n "{root}/$lock" true; done\n')

    root_mount = "21 16 8:1 / / ro,relatime - ext4 /dev/sda1 ro,norecovery\n"
    data_mount = f"40 21 9:0 / {data} rw,relatime - ext4 /dev/md0 rw\n"
    state_mount = f"36 21 8:2 / {state} rw,nosuid,nodev,noexec - ext4 /dev/sda2 rw\n"

    def reset():
        mountinfo.write_text(root_mount + data_mount + state_mount)
        (root / "mdstat").write_text("md0 : active raid1 sdb3 sdc3\n")
        (root / "swaps").write_text("Filename Type Size Used Priority\n")
        (root / "cron").touch()
        (root / "kernel").write_text("6.12.119-lcd-lab-revival-direct-services\n")
        log.unlink(missing_ok=True)
        lcd_log.unlink(missing_ok=True)
        for name in ("pending-rpc", "drain-rpc", "drain-ticks", "nfsd-threads"):
            (root / name).unlink(missing_ok=True)
        for path in root.glob("fail-*"):
            path.unlink()

    def run(action, code=0, error=None, timeout=8, extra=()):
        result = subprocess.run(["busybox", "sh", script, action, *extra], capture_output=True,
                                text=True, timeout=timeout)
        assert result.returncode == code, result
        if error is not None:
            assert error in result.stderr, result
        return result.stdout

    reset()
    assert run("status") == "REVIVAL_POWER phase=idle\n"
    assert run("prepare").endswith(f"phase=safe-poweroff step=verified mode=prepare boot={BOOT}\n")
    assert safe.read_text() == BOOT + "\n"
    displayed = lcd_log.read_text().splitlines()
    assert displayed.count("checking") == 1 and displayed[-1] == "safe-poweroff"
    expected = list(INIT_SCRIPTS) + ["revival-state", "umount", "sync"]
    assert [line.split()[0] for line in log.read_text().splitlines()] == ["revival-state", *expected]
    assert "phase=safe-poweroff" in run("status")
    safe.unlink()
    assert "step=safe-state-changed" in run("status", code=1)

    for stage, expected_step in (
        ("revival-state", "state-ownership"), ("S53revival-nfs", "nfs"),
        ("S46revival-storage-maintenance", "storage-maintenance"),
        ("S44revival-storage-events", "storage-events"),
        ("S37revival-raid-startup", "raid"), ("umount", "state"), ("sync", "synchronize"),
    ):
        reset()
        (root / f"fail-{stage}").touch()
        output = run("reboot", code=1)
        assert f"phase=error step={expected_step}" in output, (expected_step, output)
        assert not safe.exists() and "reboot" not in log.read_text()

    reset()
    (root / "swaps").write_text("Filename Type Size Used Priority\n/dev/sdz partition 65536 32768 0\n")
    assert "phase=error step=synchronize" in run("prepare", code=1)
    assert not safe.exists()

    reset()
    with (root / "layout-power-lock").open("w") as layout:
        fcntl.flock(layout, fcntl.LOCK_EX)
        assert "phase=error step=storage-preparation" in run("reboot", code=1)
        assert "phase=error step=storage-preparation" in run("status")
        assert not log.exists()

    reset()
    assert "phase=rebooting step=kernel" in run("reboot")
    assert "safe-poweroff" not in lcd_log.read_text().splitlines()
    assert log.read_text().endswith("reboot \n")
    mountinfo.write_text(root_mount + state_mount)
    assert "step=safe-state-changed" in run("status", code=1)

    reset()
    (root / "pending-rpc").touch()
    (root / "drain-rpc").touch()
    assert "phase=safe-poweroff" in run("prepare")
    assert (root / "drain-ticks").read_text() == "tick\n"

    reset()
    (root / "pending-rpc").touch()
    (root / "nfsd-threads").write_text("4\n")
    assert "phase=error step=verify" in run("poweroff", code=1,
                                           error="Still active: rpcbind nfsd-threads.")
    assert (root / "drain-ticks").read_text().splitlines() == ["tick"] * 5
    assert not safe.exists() and "qcontrol-chassis" not in log.read_text()

    reset()
    (root / "mdstat").unlink()
    mountinfo.write_text(root_mount + state_mount)
    assert "phase=safe-poweroff" in run("prepare")

    for outstanding in (root / "md_mod", root / "block/md0/md"):
        reset()
        (root / "mdstat").unlink()
        outstanding.mkdir(parents=True)
        assert "step=raid" in run("poweroff", code=1)
        assert "qcontrol-chassis" not in log.read_text()
        outstanding.rmdir()

    for profile in ("6.12.119-lcd-lab-revival-direct-services", "6.12.119-lcd-net-revival-direct-services"):
        reset()
        (root / "kernel").write_text(profile + "\n")
        assert run("can-poweroff") == "" and not log.exists()
    reset()
    (root / "fail-uart").touch()
    assert run("can-poweroff", code=1) == "" and not log.exists()
    assert run("poweroff", code=1) == "" and not log.exists()
    reset()
    (thermal / "qcontrol-chassis").chmod(0o600)
    assert run("can-poweroff", code=1) == "" and not log.exists()
    (thermal / "qcontrol-chassis").chmod(0o700)

    reset()
    (root / "kernel").write_text("unqualified\n")
    assert run("can-poweroff", code=1) == "" and not log.exists()
    assert run("poweroff", code=1) == "" and not log.exists()

    reset()
    with (root / "pic-lock").open("w") as pic:
        fcntl.flock(pic, fcntl.LOCK_EX)
        assert "phase=safe-poweroff" in run("poweroff", code=1)
        assert "qcontrol-chassis" not in log.read_text()

    for filename in ("state-lock", "raid-lock"):
        reset()
        with (root / filename).open("w") as other:
            fcntl.flock(other, fcntl.LOCK_EX)
            assert "step=storage-locks" in run("poweroff", code=1)
            assert "qcontrol-chassis" not in log.read_text()

    reset()
    (root / "preview-lock").mkdir()
    assert "step=storage-locks" in run("poweroff", code=1)
    assert "qcontrol-chassis" not in log.read_text()
    (root / "preview-lock").rmdir()

    reset()
    (root / "protection.sh").write_text("storage_guard() { protect_shutdown=1; }\n")
    install(root / "authorize", 'test "$*" = "authorize 415"\n')
    run("protective-poweroff", code=2)
    assert "step=storage-protection" in run("protective-poweroff", code=1, extra=("414",))
    assert "S46" not in log.read_text()
    reset()
    assert "phase=safe-poweroff" in run("protective-poweroff", code=1, extra=("415",))
    assert log.read_text().splitlines()[-1] == "qcontrol-chassis --direct"
    # The fixture suppresses the final 5s delay. Wait for the BusyBox
    # timeout watchdog to release its inherited PIC descriptor.
    subprocess.run(["flock", "-w", "4", root / "pic-lock", "true"], check=True, timeout=5)
    reset()
    output = run("poweroff", code=1)
    assert "phase=safe-poweroff" in output, output
    assert log.read_text().splitlines()[-1] == "qcontrol-chassis --direct"
    assert not (root / "preview-lock").exists()
    assert "phase=safe-poweroff" in run("status")

    # Exercise the scheduler itself against a mounted, managed RAID1. A
    # refusal must leave supervision, client services and cron untouched.
    policy = SOURCE.parent / "storage-policy"
    scheduler = (SOURCE.parent / "storage-maintenance/revival-storage-maintenance").read_text()
    substitutions = {
        "run=/run": f"run={root}", "sys=/sys": f"sys={root}/sys", "proc=/proc": f"proc={root}/proc",
        "state=/var/lib/revival-state": f"state={state}",
        "/usr/lib/revival/storage-topology.sh": policy / "storage-topology.sh",
        "/usr/lib/revival/storage-settings.sh": policy / "storage-settings.sh",
        "/usr/lib/revival/storage-smart.sh": policy / "storage-smart.sh",
        "/usr/lib/revival/storage-protection.sh": SOURCE.parent / "storage-protection/storage-protection.sh",
        "/usr/libexec/revival/storage-maintenance-sync": root / "sync",
        "/usr/sbin/revival-state": root / "revival-state", '"$(id -u)"': "0",
        "$3==0 && $4==0": f"$3=={os.geteuid()} && $4=={os.getegid()}",
    }
    for before, after in substitutions.items():
        assert before in scheduler, before
        scheduler = scheduler.replace(before, str(after))
    (root / "scheduler").write_text(scheduler)
    install(init / "S46revival-storage-maintenance", record +
            f'export data_mountpoint="{data}"\nexec busybox sh "{root}/scheduler" "$1"\n')
    (root / "proc/sys/kernel/random").mkdir(parents=True)
    (root / "proc/sys/kernel/random/boot_id").symlink_to(root / "boot")
    (root / "proc/self").mkdir()
    (root / "proc/self/mountinfo").symlink_to(mountinfo)
    (root / "proc/uptime").write_text("800.00 0.00\n")
    array = root / "sys/class/block/md0"
    (array / "md").mkdir(parents=True)
    (root / "sys/dev/block").mkdir(parents=True)
    (root / "sys/dev/block/9:0").symlink_to(array)
    (array / "diskseq").write_text("21\n")
    (array / "dev").write_text("9:0\n")
    (root / "revival-raid-write.owner").write_text("21 9:0 synthetic-md synthetic-fs 40\n")
    sync_action = array / "md/sync_action"
    stopping = root / "revival-storage-maintenance/stopping"

    def refused():
        output = run("reboot", code=1, timeout=18)
        assert "phase=error step=storage-maintenance" in output and "phase=quiescing" not in output
        assert not stopping.exists() and not safe.exists() and (root / "cron").exists()
        assert mountinfo.read_text() == root_mount + data_mount + state_mount
        assert [line for line in log.read_text().splitlines() if line.endswith(" stop")] == [
            "S46revival-storage-maintenance stop"]

    reset()
    sync_action.write_text("check\n")
    refused()
    assert sync_action.read_text() == "check\n"
    reset()
    sync_action.write_text("idle\n")
    with (root / "revival-raid-startup.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        started = time.monotonic()
        refused()
        assert time.monotonic() - started >= 10
    journal = state / "storage-maintenance-journal"
    journal.mkdir(mode=0o700, parents=True)
    reset()
    sync_action.write_text("check\n")
    refused()
    assert sync_action.read_text() == "check\n"

    # An earlier check finished durably just before the scheduler exited.
    # Its leftover active record gives no authority over the current check.
    reset()
    active = journal / "active"
    plan = journal / "plan-raid-check"
    active.write_text(f"raid-check 2026-12 {BOOT} 21 10 11 0 running 1796436000 no 600 1796436000\n")
    plan.write_text("1 5:2 1796436000 activation 0 - 0 0 - 0 passed 1796436100 1796436000 0 "
                    f"{BOOT}:600 passed 1796436100 1796436000 0 1796436100\n")
    active.chmod(0o600)
    plan.chmod(0o600)
    refused()
    assert sync_action.read_text() == "check\n" and active.exists()
    with (root / "revival-raid-startup.lock").open("w") as lock:
        reset()
        sync_action.write_text("idle\n")
        fcntl.flock(lock, fcntl.LOCK_EX)
        release = threading.Timer(1, fcntl.flock, args=(lock, fcntl.LOCK_UN))
        release.start()
        try:
            assert "phase=rebooting step=kernel" in run("reboot")
        finally:
            release.cancel()
            release.join()
    assert stopping.exists() and safe.exists()
    assert not active.exists() and (journal / "last").read_text() == "raid-check passed 1796436100 0\n"

print("PASS orderly shutdown, maintenance lock contention, external check refusal, service and volume gates, "
      "empty trays, reboot and guarded PIC request")

with TemporaryDirectory(prefix="revival-power-button-") as directory:
    run = Path(directory)
    service = run / "thermal"
    service.mkdir()
    status = run / "revival-orderly-power/status"
    status.parent.mkdir()
    stub = run / "poweroff"
    install(stub, f'test "$*" = poweroff\necho request >> "{run}/calls"\nsleep 1\n')
    checkpoint = SOURCE.parents[1] / "thermal-autonomy/stable/thermal-checkpoint.sh"
    code = checkpoint.read_text()
    dispatch = code[code.index("power_request() {"):code.index("\nsample_chassis() {")]
    script = f"set -eu\nrun={shlex.quote(directory)}\nservice=$run/thermal\npower_last=-3\npower_pid=\n"
    script += dispatch.replace("/usr/sbin/revival-orderly-power", shlex.quote(str(stub)))
    script += r"""
event='REVIVAL_PIC_EVENT read=sampled indicator=unchanged fan=unknown power='
power_request "${event}0" 100
power_request 'REVIVAL_PIC_EVENT read=failed indicator=unchanged fan=unknown power=1' 100
test -z "$power_pid"
power_request "${event}2" 101
first=$power_pid
power_request "${event}1" 105
test "$first" = "$power_pid"
wait "$first"
power_request "${event}1" 103
test "$first" = "$power_pid"
echo 'REVIVAL_POWER phase=safe-poweroff mode=prepare' >"$run/revival-orderly-power/status"
power_request "${event}1" 106
test "$first" = "$power_pid"
echo 'REVIVAL_POWER phase=error step=state' >"$run/revival-orderly-power/status"
power_request "${event}1" 107
test "$first" != "$power_pid"
wait "$power_pid"
test "$(wc -l <"$run/calls")" -eq 2
"""
    subprocess.run(["busybox", "sh", "-s"], input=script, text=True, check=True, timeout=8)

print("PASS PIC button ignores stale, duplicate and in-progress requests")

with TemporaryDirectory(prefix="revival-samba-stop-") as directory:
    runtime = Path(directory)
    smb = SOURCE.with_name("revival-smb-read-only").read_text()
    stop = smb[smb.index("stop_owned() {"):smb.index("\nprepare_runtime() {")]
    script = r"""
set -eu
runtime=$1
case_kind=$2
pidfile=$runtime/managed.pid
elapsed=0
owned_pid() { return 1; }
pidof() {
    [ "$1" = smbd ] &&
        { [ "$case_kind" = persistent ] || [ "$elapsed" -lt 2 ]; }
}
sleep() { elapsed=$((elapsed + $1)); }
""" + stop + r"""
if stop_owned; then
    test "$case_kind" = brief
    test "$elapsed" -eq 2
    test ! -e "$runtime/mode"
else
    test "$case_kind" = persistent
    test "$elapsed" -eq 5
    test -f "$runtime/mode"
fi
"""
    for case in ("brief", "persistent"):
        (runtime / "mode").write_text("read-write\n")
        subprocess.run(["busybox", "sh", "-s", "--", runtime, case],
                       input=script, text=True, check=True, timeout=8)

print("PASS Samba stop waits for workers after the managed parent exits and refuses persistent processes")
