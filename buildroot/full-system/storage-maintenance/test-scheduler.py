#!/usr/bin/env python3
"""Exercise scheduled maintenance against isolated MD/ATA and clock fixtures."""

import fcntl
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
POLICY = HERE.parent / "storage-policy"
BOOT = "a1b2c3d4-0102-4344-8192-010203040506"


def write(path, line, mode=0o600):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(line)
    path.chmod(mode)


def executable(path, body):
    write(path, "#!/bin/sh\nset -eu\n" + body, 0o700)


def exercise(work, busybox):
    run = work / "run"
    state = work / "state"
    array = work / "sys/class/block/md_prova"
    md = array / "md"
    journal = state / "storage-maintenance-journal"
    status = run / "revival-storage-maintenance/status.json"
    trace = work / "calls"
    notices = work / "notices"
    boot = work / "proc/sys/kernel/random/boot_id"
    policy = state / "storage-maintenance"

    def fixture_source(name, source, substitutions):
        data = source.read_text()
        for deployed, fixture in substitutions:
            assert deployed in data, deployed
            data = data.replace(deployed, str(fixture))
        target = work / name
        write(target, data)
        return target

    topology = fixture_source("topology", POLICY / "storage-topology.sh", [
        ('[ -b "$dev/${disk##*/}" ]', '[ -f "$dev/${disk##*/}" ]'),
    ])
    settings = fixture_source("settings", POLICY / "storage-settings.sh", [
        ("/var/lib/revival-state/storage-maintenance", policy),
        ("/usr/lib/revival/storage-defaults.tsv", POLICY / "defaults.tsv"),
        ("/usr/sbin/revival-state require", f"{work}/require require"),
        ("ls -ldn -- ", f"{work}/owners "),
    ])
    smart = fixture_source("smart", POLICY / "storage-smart.sh", [
        ("timeout -k 1 4 smartctl", f"{work}/smartctl"),
    ])
    script = fixture_source("scheduler", HERE / "revival-storage-maintenance", [
        ("run=/run", f"run={run}"), ("sys=/sys", f"sys={work}/sys"),
        ("dev=/dev", f"dev={work}/dev"), ("proc=/proc", f"proc={work}/proc"),
        ("state=/var/lib/revival-state", f"state={state}"), ("id -u", "printf 0"),
        ("/usr/lib/revival/storage-topology.sh", topology),
        ("/usr/lib/revival/storage-settings.sh", settings),
        ("/usr/lib/revival/storage-smart.sh", smart),
        ("/usr/libexec/revival/storage-maintenance-sync", f"{work}/sync"),
        ("/usr/libexec/revival/storage-event", f"{work}/event"),
        ("/usr/sbin/revival-state require", f"{work}/require require"),
        ("ls -ldn -- ", f"{work}/owners "),
        ("sleep 2", f"{work}/sample-window"), ("date -u", f"{work}/clock"),
    ])
    executable(work / "require", f'test "$1" = require && test -f "{work}/verified"\n')
    executable(work / "owners", 'ls -ldn -- "$@" | awk \'{$3=0; $4=0; print}\'\n')
    executable(work / "clock", f'if [ "$1" = -d ]; then exec "{busybox}" date -u "$@"; fi\ncat "{work}/clock-value"\n')
    executable(work / "sample-window", f"""
if [ -f '{work}/network-plan' ]; then
    while read -r port key amount; do
        printf '%s\\n' "$amount" > '{work}'/sys/class/net/"$port"/statistics/"$key"_bytes
    done < '{work}/network-plan'
    rm -f '{work}/network-plan'
fi
read -r cpu user nice system idle wait irq softirq steal rest < '{work}/proc/stat'
if [ -f '{work}/busy-cpu' ]; then
    user=$((user + 160))
    idle=$((idle + 40))
    rm '{work}/busy-cpu'
else
    idle=$((idle + 200))
fi
printf '%s %s %s %s %s %s %s %s %s 0 0\\n' \\
    "$cpu" "$user" "$nice" "$system" "$idle" "$wait" "$irq" "$softirq" "$steal" > '{work}/proc/stat'
""")
    executable(work / "sync", f"printf 'sync\n' >> '{trace}'\n")
    executable(work / "event", f"printf '%s\n' \"$*\" >> '{notices}'\n")
    executable(work / "smartctl", f"""
[ "$1:$2:$3:$4" = '-d:sat,16:-n:standby,90,91' ] || exit 2
shift 4
for target do :; done
disk=${{target##*/}}
printf '%s %s %s\n' "$1" "${{2:-}}" "$disk" >> '{trace}'
mode=$(cat '{work}'/"$disk-mode")
case "$mode" in
    standby) printf '%s\n' 'Device is in STANDBY mode, exit(90)'; exit 90 ;;
    unsupported) exit 91 ;;
esac
if [ "$#" = 1 ]; then
    printf '%s\n' 'Device is in ACTIVE or IDLE mode'
    exit 0
fi
if [ "$1" = -t ]; then
    test "$mode" = passed
    printf '%s\n' running > '{work}'/"$disk-mode"
    printf '%s\n' 'Testing has begun.'
    exit 0
fi
test "$1:$2" = -H:-c
case "$mode" in
    passed) code=0 ;;
    running) code=249 ;;
    failed) code=112 ;;
    interrupted) code=32 ;;
    *) exit 2 ;;
esac
printf '%s\n' 'SMART overall-health self-assessment test result: PASSED'
printf 'Self-test execution status:     ( %s) fixture\n' "$code"
""")

    def read_lines():
        return trace.read_text().splitlines() if trace.exists() else []

    def calls():
        return [line for line in read_lines() if line.startswith("-t ")]

    def smart_calls():
        return [line for line in read_lines() if line.startswith(("-t ", "-H "))]

    def settings_for(**values):
        defaults = dict(line.split("\t") for line in (POLICY / "defaults.tsv").read_text().splitlines())
        write(policy, "".join(f"{key}\t{value}\n" for key, value in (defaults | values).items()))

    def clock(value="2026 2026-49 2026-12 6 05 02 1796436000"):
        write(work / "clock-value", value + "\n")

    uptime = 150

    def tick(action="tick", expected=0, seconds=300):
        nonlocal uptime
        uptime += seconds
        write(work / "proc/uptime", f"{uptime}.00 0.00\n")
        result = subprocess.run([busybox, "sh", script, action], capture_output=True, text=True, timeout=5,
                                env=os.environ | {"data_mountpoint": "/srv/fixture/secondary"})
        assert result.returncode == expected, result
        return json.loads(status.read_text())

    def disk(role, name, driver="ata"):
        path = work / f"sys/devices/mock/{driver}{role}/host/target/0:0:0:0/block/{name}"
        rd = md / f"rd{role}"
        write(path / f"{name}3/partition", "3\n")
        write(path / "queue/rotational", "1\n")
        write(path / "stat", "2 0 20 0 4 0 40 0 0 0 0\n")
        write(path / "diskseq", f"{10 + role}\n")
        write(path / "device/power/runtime_status", "active\n")
        write(rd / "state", "in_sync\n")
        (rd / "block").symlink_to(path / f"{name}3")
        (work / "sys/block").mkdir(exist_ok=True)
        (work / "sys/block" / name).symlink_to(path)
        write(work / "dev" / name, "")
        write(work / f"{name}-mode", "passed\n")
        return path

    write(boot, BOOT + "\n")
    write(work / "proc/stat", "cpu 100 0 0 100 0 0 0 0 0 0\n")
    for port in ("eth0", "eth1"):
        for counter in ("rx", "tx"):
            write(work / f"sys/class/net/{port}/statistics/{counter}_bytes", "100\n")
    clock()
    assert tick("start")["status"] == "disabled"
    assert not journal.exists() and not read_lines()
    write(work / "verified", "")
    settings_for(smart_short_enabled="true")
    assert tick()["reason"] == "identity"
    write(array / "diskseq", "21\n")
    write(array / "dev", "9:7\n")
    block_ids = work / "sys/dev/block"
    block_ids.mkdir(parents=True)
    (block_ids / "9:7").symlink_to(array)
    write(array / "ro", "0\n")
    for name, value in (("level", "raid1"), ("raid_disks", "2"), ("degraded", "0"),
                        ("sync_action", "idle"), ("array_state", "clean"),
                        ("sync_min", "0"), ("sync_max", "max")):
        write(md / name, value + "\n")
    first = disk(0, "sdb")
    disk(1, "sdc")
    mountinfo = work / "proc/self/mountinfo"
    write(mountinfo, "44 2 9:7 / /srv/fixture/secondary rw - ext4 /dev/md_prova rw\n")
    owner = run / "revival-raid-write.owner"
    write(owner, "20 9:7 mock-array mock-fs 44\n")
    assert tick()["reason"] == "identity" and not smart_calls()
    write(owner, "21 9:7 mock-array mock-fs 44\n")

    write(first / "stat", "2 0 20 0 4 0 40 0 1 0 0\n")
    assert tick()["reason"] == "busy" and not smart_calls()
    write(first / "stat", "2 0 20 0 4 0 40 0 0 0 0\n")
    with (run / "revival-raid-startup.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        locked = tick()
        assert locked["reason"] == "busy" and locked["job"] == "smart-short" and not smart_calls(), locked
        assert locked["deadline"] == 1796439600 and locked["next"] == 1797040800, locked
    write(work / "network-plan", "eth0 rx 2200100\neth1 tx 2200100\n")
    write(work / "busy-cpu", "")
    short = tick()
    assert short["reason"] == "settling" and short["deadline"] == 1796439600 and not calls(), short
    assert short["next"] == 1797040800 and short["next_job"] == "smart-short", short
    write(work / "sdc-mode", "standby\n")
    assert tick()["reason"] == "standby" and not calls()
    write(work / "sdc-mode", "unsupported\n")
    assert tick()["reason"] == "unsupported" and not calls()
    write(work / "sdc-mode", "passed\n")
    assert tick()["reason"] == "settling" and not calls()
    with (run / "revival-raid-startup.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        quiet = run / "revival-storage-maintenance/quiet"
        before_lock = quiet.read_text()
        assert tick(seconds=150)["reason"] == "busy" and not calls()
        assert quiet.read_text() == before_lock
    write(work / "busy-cpu", "")
    write(work / "network-plan", "eth0 rx 4400200\neth1 tx 4400200\n")
    first_start = tick(seconds=150)
    assert first_start["job"] == "smart-short" and first_start["status"] == "running", first_start
    assert calls() == ["-t short sdb"]
    assert read_lines().index("sync") < read_lines().index("-t short sdb")
    assert (run / "revival-storage-maintenance/active").exists()
    assert tick()["status"] == "running" and calls() == ["-t short sdb"]
    write(work / "sdb-mode", "passed\n")
    assert tick()["status"] == "running" and calls() == ["-t short sdb"]
    assert tick()["status"] == "running" and calls() == ["-t short sdb", "-t short sdc"]
    write(work / "sdc-mode", "passed\n")
    completed = tick()
    assert completed["last"]["result"] == "passed" and completed["job"] is None, completed
    assert not (run / "revival-storage-maintenance/active").exists()
    with (run / "revival-raid-startup.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        idle = tick()
        assert idle["status"] == "idle" and idle["next"] == 1797040800 and len(calls()) == 2, idle

    clock("2026 2026-49 2026-12 6 05 03 1796439600")
    settings_for(smart_long_enabled="true", smart_long_day="5")
    write(work / "network-plan", "eth0 rx 6600300\neth1 tx 6600300\n")
    assert tick()["reason"] == "network" and len(calls()) == 2
    assert tick()["reason"] == "settling"
    write(work / "busy-cpu", "")
    assert tick(seconds=150)["reason"] == "load" and len(calls()) == 2
    assert tick(seconds=150)["reason"] == "settling"
    assert tick()["job"] == "smart-long" and calls()[-1] == "-t long sdb"
    write(work / "busy-cpu", "")
    write(work / "network-plan", "eth0 rx 8800400\neth1 tx 8800400\n")
    continuing = tick()
    assert continuing["job"] == "smart-long" and continuing["status"] == "running", continuing
    assert (work / "busy-cpu").exists() and (work / "network-plan").exists()
    (work / "busy-cpu").unlink()
    (work / "network-plan").unlink()
    write(boot, "d1b2c3d4-0102-4344-8192-010203040506\n")
    assert tick()["last"]["result"] == "interrupted"
    write(work / "sdb-mode", "passed\n")
    assert tick()["status"] == "idle" and len(calls()) == 3

    settings_for(raid_check_enabled="true", raid_check_day="5")
    write(mountinfo, "44 2 9:7 / /srv/fixture/secondary ro - ext4 /dev/md_prova ro\n")
    assert tick()["reason"] == "readonly" and (md / "sync_action").read_text() == "idle\n"
    write(mountinfo, "44 2 9:7 / /srv/fixture/secondary rw - ext4 /dev/md_prova rw\n")
    write(md / "sync_min", "120\n")
    assert tick()["reason"] == "unsupported" and (md / "sync_action").read_text() == "idle\n"
    write(md / "sync_min", "0\n")
    assert tick()["reason"] == "settling"
    started = tick()
    assert started["job"] == "raid-check" and (md / "sync_action").read_text() == "check\n"
    write(md / "sync_completed", "50 / 100\n")
    assert tick()["status"] == "running"
    write(md / "last_sync_action", "check\n")
    write(md / "sync_action", "idle\n")
    write(md / "mismatch_cnt", "8\n")
    mismatch = tick()
    assert mismatch["last"]["result"] == "mismatch" and mismatch["last"]["mismatches"] == 8, mismatch
    assert "maintenance-mismatch" in notices.read_text()
    assert tick()["status"] == "idle" and (md / "sync_action").read_text() == "idle\n"

    clock("2027 2027-01 2027-01 2 05 03 1799118000")
    assert tick()["reason"] == "settling"
    assert tick()["job"] == "raid-check"
    intent = (journal / "active").read_text().replace(" running ", " intent ")
    write(journal / "active", intent)
    write(md / "sync_action", "idle\n")
    stale = tick()
    assert stale["last"]["result"] == "unverified" and "mismatches" not in stale["last"], stale
    assert notices.read_text().count("maintenance-mismatch") == 1

    clock("2027 2027-05 2027-02 5 05 03 1801796400")
    assert tick()["reason"] == "settling"
    assert tick()["job"] == "raid-check"
    assert tick("stop")["last"]["result"] == "interrupted"
    assert (md / "sync_action").read_text() == "idle\n"
    assert tick()["reason"] == "stopping"
    assert tick("start")["status"] == "idle"
    write(md / "sync_action", "check\n")
    assert tick("stop", expected=1)["reason"] == "stopping"
    assert (md / "sync_action").read_text() == "check\n"
    write(md / "sync_action", "idle\n")
    clock("2027 2027-09 2027-03 5 05 03 1804215600")
    write(work / "sdc-mode", "standby\n")
    blocked = tick("start")
    assert blocked["reason"] == "standby" and blocked["deadline"] == 1804219200, blocked
    assert (journal / "wait-raid-check").exists()
    clock("2027 2027-09 2027-03 5 05 04 1804219200")
    missed = tick()
    assert missed["status"] == "idle" and missed["last"]["result"] == "interrupted", missed
    assert missed["missed"] == {"job": "raid-check", "time": 1804219200, "deadline": 1804219200}, missed
    assert missed["next"] is not None and missed["next"] > 1804219200 and missed["deadline"] is None, missed
    assert not (journal / "wait-raid-check").exists() and (md / "sync_action").read_text() == "idle\n"
    assert tick()["missed"] == missed["missed"] and notices.read_text().count("maintenance-missed") == 1
    clock("2027 2027-14 2027-04 1 05 03 1806894000")
    write(work / "sdc-mode", "passed\n")
    settings_for(raid_check_enabled="true", raid_check_day="5", raid_check_hour="3")
    assert tick()["reason"] == "settling"
    assert (journal / "wait-raid-check").exists()
    settings_for(raid_check_enabled="true", raid_check_day="5", raid_check_hour="4",
                 smart_long_enabled="true", smart_long_day="5", smart_long_hour="4")
    rescheduled = tick()
    assert rescheduled["status"] == "idle" and rescheduled["next"] == 1806897600, rescheduled
    assert not (journal / "wait-raid-check").exists()
    assert rescheduled["missed"] == missed["missed"]
    clock("2027 2027-14 2027-04 1 05 04 1806897600")
    conflict = tick()
    assert conflict["job"] == "smart-long" and conflict["reason"] == "settling", conflict
    assert conflict["queued"] == [
        {"job": "smart-long", "deadline": 1806901200},
        {"job": "raid-check", "deadline": 1806901200},
    ], conflict
    scheduled = tick()
    assert scheduled["status"] == "running" and scheduled["job"] == "smart-long", scheduled
    assert (md / "sync_action").read_text() == "idle\n"
    running = tick()
    assert running["queued"] == [{"job": "raid-check", "deadline": 1806901200}], running
    print("PASS load gates, quiet hysteresis, deadlines, rescheduling, queued conflicts, RAID scope and reboot dedup")


if __name__ == "__main__":
    busybox = shutil.which("busybox")
    assert busybox, "BusyBox is required"
    with tempfile.TemporaryDirectory(prefix="revival-storage-maintenance-") as fixture:
        exercise(Path(fixture), busybox)
