#!/usr/bin/env python3
"""Exercise storage health and timer policy against an isolated sysfs fixture."""

import fcntl
import hashlib
import json
from pathlib import Path
import shutil
import stat
import subprocess
import tempfile
import time


HERE = Path(__file__).resolve().parent


def write(path, contents, mode=0o600):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(contents)
    path.chmod(mode)


def wake_sequences(work, members, sample, commands):
    """Use the deployed state machine, including the thermal and protection handoff."""
    root = work / "run/revival-storage-health"
    marker = work / "run/revival-storage-maintenance/active"
    memory = root / "confirmed-1"
    write(work / "interval", "30\n")

    def step(t, mode, action="thermal", reads=None):
        if reads is None:
            reads = int((members[1] / "stat").read_text().split()[0])
        write(work / "sdc-mode", mode + "\n")
        write(members[1] / "stat", f"{reads} 0 0 0 2 0 0 0 0 0 0 0 0 0 0 0 0\n")
        value = sample(t, action)["disks"][1]
        if value["power_state"] == "unknown":
            assert (root / "thermal").read_text().splitlines()[2].split()[3] == "unknown"
            assert (root / "protection-input").read_text().splitlines()[2].split()[2:5] == [
                "unknown", "-", "-"]
        assert len((root / "power-1").read_text().split()) == 15
        return value

    def begin(t, *, reads=None):
        assert step(t, "standby")["power_state"] == "standby"
        before = len(commands())
        value = step(t + 33, "unsupported", reads=reads)
        assert value["power_state"] == "unknown" and len(commands()) == before
        return value["energy"]["observed_wakes"]

    # H3 sampler stamps with an additional cache hit and a cron handoff.
    write(work / "sdb-mode", "standby\n")
    step(3270, "healthy")
    count = begin(3335)
    assert step(3370, "healthy", "sample")["power_state"] == "unknown"
    first = step(3401, "healthy", "sample", 13)
    assert first["energy"]["observed_wakes"] == count + 1
    assert first["energy"]["last_wake_cause"] == "block-io"
    assert first["sampled_uptime_seconds"] == 3401
    assert step(3402, "healthy", reads=13)["energy"]["observed_wakes"] == count + 1
    assert step(3434, "standby", reads=13)["power_state"] == "standby"

    # No new I/O at the positive probe. An I/O observed at the uncertain
    # step alone must not be reported as a known cause at the next step.
    count = begin(3500, reads=14)
    n = len(commands())
    again = step(3575, "healthy", reads=14)
    assert again["energy"]["observed_wakes"] == count + 1
    assert again["energy"]["last_wake_cause"] == "unknown"
    assert again["sampled_uptime_seconds"] == 3575 and len(commands()) == n + 1
    count = begin(3600)
    assert step(3660, "error")["power_state"] == "unknown"
    assert step(3676, "healthy")["energy"]["observed_wakes"] == count
    count = begin(3700)
    assert step(3766, "standby")["energy"]["observed_wakes"] == count
    assert step(3799, "healthy")["energy"]["observed_wakes"] == count + 1

    # Lost, torn, malformed, obsolete or temporally impossible confirmation.
    for i, fault in enumerate(("missing", "incomplete", "future", "extra", "wrong", "suspended")):
        t = 3850 + 90*i
        count = begin(t)
        key, state, stamp = memory.read_text().split()
        if fault == "missing":
            memory.unlink()
        elif fault == "incomplete":
            write(memory, f"{key} standby {stamp}")
        elif fault == "future":
            write(memory, f"{key} standby {t+34}\n")
        elif fault == "extra":
            write(memory, f"{key} standby {stamp} more\n")
        elif fault == "wrong":
            write(memory, f"invalid standby {stamp}\n")
        else:
            pm = members[1] / "device/power/runtime_status"
            write(pm, "suspended\n")
            assert step(t+40, "healthy")["power_state"] == "host-suspended"
            write(pm, "active\n")
        assert step(t+66, "healthy")["energy"]["observed_wakes"] == count

    # Missing optional memory must leave the protective publication intact.
    memory.unlink()
    memory.mkdir()
    count = begin(4410)
    assert step(4476, "healthy")["energy"]["observed_wakes"] == count
    memory.rmdir()
    sentinel = work / "untouched"
    write(sentinel, "intact\n")
    memory.symlink_to(sentinel)
    count = begin(4500)
    assert step(4566, "healthy")["energy"]["observed_wakes"] == count
    assert sentinel.read_text() == "intact\n"
    memory.unlink()

    count = begin(4600)
    write(marker, "active\n")
    n = len(commands())
    reserved = step(4666, "healthy", "sample")
    assert reserved["energy"]["observed_wakes"] == count + 1
    assert reserved["energy"]["smart_refresh"] == "maintenance" and len(commands()) == n
    marker.unlink()

    # Different physical generations with the same name must start clean.
    wwid = members[1] / "device/wwid"
    write(wwid, "naa.50014ee201230001\n")
    begin(4700)
    write(members[1] / "diskseq", "41\n")
    assert step(4766, "healthy")["energy"]["observed_wakes"] == 0
    begin(4800)
    write(wwid, "naa.50014ee201230002\n")
    assert step(4866, "healthy")["energy"]["observed_wakes"] == 0
    begin(4900)
    wwid.unlink()
    assert step(4966, "healthy")["energy"]["observed_wakes"] == 0

    # A full query losing CHECK POWER MODE after a positive probe cannot
    # resurrect the prior standby at the next successful power observation.
    count = begin(5000)
    write(work / "sdc-exit", "91\n")
    write(work / "sdc-output", "CHECK POWER MODE not implemented, exit(91)\n")
    failed = step(5066, "healthy")
    assert failed["power_state"] == "unknown" and failed["energy"]["observed_wakes"] == count + 1
    (work / "sdc-output").unlink()
    assert step(5099, "healthy")["energy"]["observed_wakes"] == count + 1


CLEAR_BBL = {"status": "clear", "unknown": 0, "affected": 0, "sectors": [0, 0],
             "pending": [0, 0], "flags": [0, 0], "overlap": 0}


def exercise(work, busybox, *, wakes=False, bbl=False):
    snapshot = work / "run/revival-storage-health/status.json"
    calls = work / "calls"
    mountinfo = work / "proc/self/mountinfo"
    array = work / "sys/class/block/md7"
    policy = work / "state/storage-standby"
    source = (HERE / "revival-storage-health").read_text()
    topology = (HERE / "storage-policy/storage-topology.sh").read_text()
    write(work / "topology", topology.replace('[ -b "$dev/${disk##*/}" ]', '[ -f "$dev/${disk##*/}" ]'))
    smart = (HERE / "storage-policy/storage-smart.sh").read_text()
    for name in ("storage-smart-decode.awk", "storage-smart-history.awk"):
        write(work / name, (HERE / "storage-policy" / name).read_text())
    smart = smart.replace("timeout -k 1 4 smartctl", f"{work}/bin/timeout -k 1 4 smartctl")
    smart = smart.replace("/usr/sbin/revival-state require", f"{work}/bin/state require")
    smart = smart.replace("ls -ldn -- ", f"{work}/bin/ls -ldn -- ")
    smart = smart.replace("date +%s", f"cat {work}/epoch")
    smart = smart.replace("/usr/lib/revival/storage-smart-history.awk", str(work / "storage-smart-history.awk"))
    write(work / "smart", smart)
    write(work / "epoch", "1700000000\n")
    subprocess.run(["cc", "-std=c11", "-O2", "-Wall", "-Wextra", "-Wformat=2", "-Werror",
                    HERE / "storage-health-native/health.c", "-o", work / "bbl"], check=True)
    write(work / "settings", 'load_storage_settings() { smart_minutes=$(cat "$W/interval" 2>/dev/null || printf 0); }\n')
    for deployed, fixture in (
        ("/usr/sbin/revival-storage-health-c", str(work / "bbl")),
        ("run=/run", f"run={work}/run"),
        ("sys=/sys", f"sys={work}/sys"),
        ("dev=/dev", f"dev={work}/dev"),
        ("proc=/proc", f"proc={work}/proc"),
        ('"$proc/$$/stat"', '"/proc/$$/stat"'),
        ("state=/var/lib/revival-state", f"state={work}/state"),
        ("id -u", "printf 0"),
        ("/usr/lib/revival/storage-smart-decode.awk", str(work / "storage-smart-decode.awk")),
        ("/usr/libexec/revival/storage-protection", str(work / "bin/storage-protection")),
        ("/usr/lib/revival/storage-topology.sh", str(work / "topology")),
        ("/usr/libexec/revival/storage-event", str(work / "bin/storage-event")),
        ("/usr/lib/revival/storage-settings.sh", str(work / "settings")),
        ("/usr/sbin/revival-state require", f"{work}/bin/state require"),
        ("ls -ldn -- ", f"{work}/bin/ls -ldn -- "),
        ("logger -p ", f"{work}/bin/logger -p "),
        ("/usr/lib/revival/storage-smart.sh", str(work / "smart")),
    ):
        assert deployed in source, deployed
        source = source.replace(deployed, fixture)
    script = work / "health"
    write(script, source)
    write(work / "bin/state", '#!/bin/sh\n[ "$1" = require ] && [ -f "$W/verified" ]\n', 0o700)
    write(work / "bin/ls", """#!/bin/sh
"$BUSYBOX" ls "$@" | "$BUSYBOX" awk '{$3=0; $4=0; print}'
""", 0o700)
    write(work / "bin/logger", '#!/bin/sh\nprintf "%s\\n" "$*" >>"$W/notices"\n', 0o700)
    write(work / "bin/storage-event", '#!/bin/sh\nprintf "%s\\n" "$*" >>"$W/critical-events"\n', 0o700)
    write(work / "bin/timeout", """#!/bin/sh
[ "$1:$2:$3:$4:$5:$6:$7:$8" = "-k:1:4:smartctl:-d:sat,16:-n:standby,90,91" ] || exit 99
shift 8
printf '%s\n' "$*" >>"$W/calls"
for target do :; done
IFS= read -r mode <"$W/${target##*/}-mode" || exit 2
case "$mode" in
    standby) printf '%s\n' 'Device is in STANDBY mode, exit(90)'; exit 90 ;;
    unsupported) printf '%s\n' 'CHECK POWER MODE not implemented, exit(91)'; exit 91 ;;
    sleep) printf '%s\n' 'Device is in SLEEP mode, exit(90)'; exit 90 ;;
    error) exit 2 ;;
    ambiguous) exit 90 ;;
esac
if [ "$1" = -s ]; then
    test ! -f "$W/${target##*/}-timer-error" || exit 4
    printf 'Standby timer set to %s (fixture)\n' "${2#standby,}"
    exit 0
fi
if [ "$#" = 1 ]; then
    printf '%s\n' 'Device is in ACTIVE or IDLE mode'
    exit 0
fi
[ "$#:$1:$2:$3:$4:$5:$6" = "7:-H:-A:-l:error:-l:selftest" ] || exit 98
if [ -f "$W/${target##*/}-output" ]; then
    cat "$W/${target##*/}-output"
    exit "$(cat "$W/${target##*/}-exit")"
fi
if [ "$mode" = failed ]; then
    printf '%s\n' 'SMART overall-health self-assessment test result: FAILED!'
    exit 8
fi
printf '%s\n' 'SMART overall-health self-assessment test result: PASSED' \
    '  5 Reallocated_Sector_Ct   0x0033   200   200   140    Pre-fail  Always   -       0' \
    '194 Temperature_Celsius     0x0022   118   103   000    Old_age   Always   -       31 (Min/Max 5/48)' \
    '198 Offline_Uncorrectable  0x0030   200   200   000    Old_age   Offline  -       0'
pending=0
if [ "$mode" = warning ]; then pending=3; fi
printf '197 Current_Pending_Sector  0x0032   200   200   000    Old_age   Always   -       %s\n' "$pending"
""", 0o700)

    evaluator = work / "bin/storage-protection"
    submitted = work / "submitted"
    run_directory = snapshot.parent
    write(evaluator, """#!/bin/sh
set -eu
runtime=$W/run/revival-storage-health
if [ "$#" = 2 ] && [ "$1" = try-lock ]; then
    case "$2" in 8|9) ;; *) exit 2 ;; esac
    [ ! -e "$W/fail-$2" ] || exit 1
    flock -n -E 75 "$2"
    if [ "$2" = 9 ] && [ -e "$W/stop-during" ]; then : > "$runtime/stopping"; fi
    exit 0
fi
[ "$#" = 1 ] && [ "$1" = submit ] || exit 2
[ ! -e /proc/$$/fd/9 ]
[ /proc/$$/fd/8 -ef "$runtime/sample.lock" ]
# Independent opens test lock ownership, even if a waiting parent kept a copy.
exec 6>"$runtime/sample.lock" 7>"$W/run/revival-raid-startup.lock"
flock -n 7
rc=0
flock -n -E 75 6 || rc=$?
[ "$rc" = 75 ]
cat > "$runtime/protection-input"
cat "$runtime/protection-input" > "$W/submitted"
exec 8>&-
flock -n 6
if [ -e "$W/submit-rc" ]; then read -r rc < "$W/submit-rc"; exit "$rc"; fi
""", 0o700)

    def sample(uptime, action="sample", expected=0, *, delivered=None):
        if submitted.exists():
            submitted.unlink()
        write(work / "proc/uptime", f"{uptime}.00 0.00\n")
        result = subprocess.run([busybox, "sh", script, action],
                                env={"PATH": "/usr/bin:/bin", "W": str(work), "BUSYBOX": busybox},
                                capture_output=True, text=True, timeout=6)
        assert result.returncode == expected and not result.stderr, result
        if delivered is None:
            delivered = expected == 0
        if delivered:
            assert submitted.read_bytes() == (run_directory / "protection-input").read_bytes()
        else:
            assert not submitted.exists()
        raw = snapshot.read_text()
        assert len(raw) <= 24576 and stat.S_IMODE(snapshot.stat().st_mode) == 0o644
        return json.loads(raw)

    def command_log(*, power=False):
        lines = calls.read_text().splitlines() if calls.exists() else []
        return [line for line in lines if line.startswith(str(work)) == power]

    members = []

    def disk(role, name, driver="ata"):
        path = work / f"sys/devices/mock/{driver}{role}/host/target/0:0:0:0/block/{name}"
        rd = array / f"md/rd{role}"
        write(path / f"{name}3/partition", "3\n")
        write(path / "queue/rotational", "1\n")
        write(path / "stat", "1 0 0 0 2 0 0 0 0 0 0 0 0 0 0 0 0\n")
        write(path / "diskseq", f"{10 + role}\n")
        write(path / "device/power/runtime_status", "active\n")
        write(path / "device/iotmo_cnt", "0x0\n")
        write(rd / "state", "in_sync\n")
        write(rd / "slot", f"{role}\n")
        write(rd / "offset", "0\n")
        write(rd / "bad_blocks", "")
        write(rd / "unacknowledged_bad_blocks", "")
        (rd / "block").symlink_to(path / f"{name}3")
        (work / "sys/block").mkdir(exist_ok=True)
        (work / "sys/block" / name).symlink_to(path)
        write(work / "dev" / name, "")
        write(work / f"{name}-mode", "healthy\n")
        members.append(path)

    assert sample(1)["raid"]["state"] == "absent"
    assert command_log() == []
    evaluator.rename(work / "disabled")
    assert sample(2, expected=1)["uptime_seconds"] == 1
    (work / "disabled").rename(evaluator)
    for fd in (8, 9):
        fail = work / f"fail-{fd}"
        fail.touch()
        assert sample(3, expected=1)["uptime_seconds"] == 1
        fail.unlink()
    for rc in (1, 75):
        write(work / "submit-rc", f"{rc}\n")
        assert sample(4, expected=rc, delivered=True)["uptime_seconds"] == 4
    (work / "submit-rc").unlink()
    (work / "stop-during").touch()
    assert sample(5, expected=76)["uptime_seconds"] == 5
    (work / "stop-during").unlink()
    assert sample(6, "thermal", expected=76)["uptime_seconds"] == 5
    sample(7, "start")
    write(array / "diskseq", "20\n")
    write(array / "dev", "9:7\n")
    block_ids = work / "sys/dev/block"
    block_ids.mkdir(parents=True)
    (block_ids / "9:7").symlink_to(array)
    write(array / "md/level", "raid1\n")
    write(array / "md/reshape_position", "none\n")
    write(array / "md/component_size", "65536\n")
    write(array / "md/raid_disks", "2\n")
    write(array / "md/degraded", "0\n")
    write(array / "md/sync_action", "idle\n")
    disk(0, "sdb")
    disk(1, "sdc")
    managed_mount = "44 2 9:7 / /srv/revival/data rw - ext4 /dev/md7 rw\n"
    write(mountinfo, managed_mount)
    write(work / "run/revival-raid-write.owner", "19 9:7 mock-array mock-fs 44\n")
    assert sample(10)["raid"]["state"] == "unmanaged"
    assert command_log() == []

    write(work / "run/revival-raid-write.owner", "20 9:7 01234567:89abcdef:01234567:89abcdef mock-fs 44\n")
    write(mountinfo, managed_mount + "48 44 9:0 / /srv/revival/data rw - ext4 /dev/md0 rw\n")
    assert sample(12)["raid"]["state"] == "unmanaged" and command_log() == []
    write(mountinfo, managed_mount)
    write(array / "md/uuid", "87654321-89ab-cdef-0123-456789abcdef\n")
    assert sample(14)["raid"]["state"] == "unmanaged" and command_log() == []
    write(array / "md/uuid", "01234567-89ab-cdef-0123-456789abcdef\n")
    if bbl:
        bbl_samples(work, array / "md", sample, command_log)
        return
    if wakes:
        wake_sequences(work, members, sample, command_log)
        return
    write(work / "sdc-mode", "warning\n")
    healthy = sample(20)
    assert healthy["raid"] == {"state": "healthy", "degraded": 0, "sync_action": "idle", "bbl": CLEAR_BBL}, healthy
    first, second = healthy["disks"]
    assert first["state"] == "healthy" and first["temperature_c"] == 31, first
    assert first["power_state"] == "spinning" and first["timer_state"] == "default"
    assert first["energy"]["mode"] == "firmware-default"
    assert first["energy"]["last_activity_uptime_seconds"] is None
    assert first["energy"]["smart_acquisitions"] == 1
    assert first["energy"]["smart_attempts"] == first["energy"]["power_probes"] == 1
    assert first["reallocated_sectors"] == 0 and second["pending_sectors"] == 3
    assert second["state"] == "warning"
    assert command_log() == [f"-H -A -l error -l selftest {work}/dev/sdb", f"-H -A -l error -l selftest {work}/dev/sdc"]
    before_notices = (work / "notices").read_text()
    idle = sample(320)
    assert len(command_log()) == 2, command_log()
    assert idle["disks"][1]["state"] == "deferred"
    assert idle["disks"][1]["last_smart_state"] == "warning"
    assert idle["disks"][1]["sampled_uptime_seconds"] == 20
    assert idle["disks"][1]["energy"]["quiet_seconds"] == 300
    assert idle["cpu_usage"]["clock_ticks_per_second"] == 100
    for metric in ("power_probe_ticks", "smart_acquisition_ticks", "cache_and_policy_ticks"):
        assert idle["cpu_usage"][metric] >= healthy["cpu_usage"][metric] >= 0
    assert (work / "notices").read_text() == before_notices

    write(work / "interval", "30\n")
    write(members[1] / "stat", "2 0 0 0 2 0 0 0 0 0 0 0 0 0 0 0 0\n")
    assert sample(321)["disks"][1]["state"] == "deferred"
    assert len(command_log()) == 2
    (work / "interval").unlink()
    marker = work / "run/revival-storage-maintenance/active"
    secondary = marker.parent / "11111111-2222-4333-8444-555555555555/active"
    write(marker, "")
    assert sample(322)["disks"][1]["state"] == "deferred"
    assert len(command_log()) == 2
    marker.unlink()

    # An additional array's running test must not mask a primary refresh.
    write(secondary, "smart-long\n")
    write(secondary.parent / "resources", " 23 24\n")
    write(members[1] / "stat", "3 0 0 0 2 0 0 0 0 0 0 0 0 0 0 0 0\n")
    assert sample(323)["disks"][1]["sampled_uptime_seconds"] == 323
    secondary.unlink()

    write(members[1] / "stat", "2 0 0 0 2 0 0 0 0 0 0 0 0 0 0 0 0\n")
    write(work / "sdc-mode", "standby\n")
    assert sample(620)["disks"][1]["state"] == "standby"
    write(work / "sdc-mode", "unsupported\n")
    assert sample(920)["disks"][1]["state"] == "power-unknown"
    write(work / "sdc-mode", "ambiguous\n")
    assert sample(1220)["disks"][1]["power_state"] == "unknown"
    write(work / "sdc-mode", "failed\n")
    write(members[1] / "device/iotmo_cnt", "0x1\n")
    assert sample(1520)["disks"][1]["last_smart_state"] == "failed"
    assert (work / "critical-events").read_text() == "error smart-failed sdc: esito SMART non riuscito\n"
    assert (work / "run/revival-storage-health/critical-smart-1").read_text() == "11 1520\n"
    write(members[1] / "device/power/runtime_status", "suspended\n")
    pre_suspend = command_log()
    sleeping = sample(1820)
    assert sleeping["disks"][1]["power_state"] == "host-suspended"
    assert sleeping["disks"][1]["last_smart_state"] == "failed"
    assert command_log() == pre_suspend
    assert len((work / "critical-events").read_text().splitlines()) == 1
    write(members[1] / "device/power/runtime_status", "active\n")
    write(work / "sdc-mode", "healthy\n")

    write(array / "md/degraded", "1\n")
    write(array / "md/rd1/state", "faulty\n")
    write(policy, "30\n")
    write(work / "verified", "")
    degraded = sample(2120)
    assert degraded["raid"]["state"] == "degraded" and len(degraded["disks"]) == 1
    assert command_log() == pre_suspend
    write(array / "md/degraded", "0\n")
    write(array / "md/rd1/state", "in_sync\n")
    write(array / "md/sync_action", "check\n")
    assert sample(2420)["raid"]["state"] == "busy"
    assert not any("-s " in line for line in command_log())
    write(array / "md/sync_action", "idle\n")
    write(policy, "30\n", 0o640)
    sample(2720)
    assert not any("-s " in line for line in command_log())
    write(policy, "30\n\n")
    sample(3020)
    assert not any("-s " in line for line in command_log())
    write(policy, "5\n")
    sample(3320)
    assert not any("-s " in line for line in command_log())

    write(policy, "30\n")
    sample(3620)
    timer_calls = [line for line in command_log() if line.startswith("-s ")]
    assert timer_calls == [f"-s standby,241 {work}/dev/sdb", f"-s standby,241 {work}/dev/sdc"], timer_calls
    before_repeat = command_log()
    sample(3920)
    assert command_log() == before_repeat
    write(policy, "off\n")
    sample(4220)
    assert command_log()[-2:] == [f"-s standby,0 {work}/dev/sdb", f"-s standby,0 {work}/dev/sdc"]
    before_replace = command_log()
    write(members[1] / "queue/rotational", "0\n")
    write(policy, "60\n")
    incomplete = sample(4520)
    assert incomplete["timer_policy"] == "60"
    assert [disk["timer_state"] for disk in incomplete["disks"]] == ["pending"]
    assert command_log() == before_replace

    with (work / "run/revival-raid-startup.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        assert sample(4820, expected=75)["uptime_seconds"] == 4520
    assert command_log() == before_replace
    with (run_directory / "sample.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        assert sample(4821, "thermal", expected=75)["uptime_seconds"] == 4520
        with subprocess.Popen([busybox, "sh", script, "stop"]) as stopping:
            for _ in range(20):
                if (run_directory / "stopping").exists():
                    break
                time.sleep(0.01)
            assert (run_directory / "stopping").exists() and stopping.poll() is None
            fcntl.flock(lock, fcntl.LOCK_UN)
            assert stopping.wait(timeout=3) == 0
    assert sample(5420, expected=76)["uptime_seconds"] == 4520
    assert sample(5720, "start")["uptime_seconds"] == 5720

    write(members[1] / "queue/rotational", "1\n")
    policy.unlink()
    current = sample(6020, "thermal")
    assert [disk["sampled_uptime_seconds"] for disk in current["disks"]] == [6020, 6020]
    before_idle = command_log()
    power_before = len(command_log(power=True))
    for now in range(6050, 6230, 30):
        assert [disk["power_state"] for disk in sample(now, "thermal")["disks"]] == ["spinning", "spinning"]
    assert len(command_log(power=True)) == power_before + 12
    assert command_log() == before_idle
    assert [disk["sampled_uptime_seconds"] for disk in sample(6230, "thermal")["disks"]] == [6230, 6230]
    assert [disk["sampled_uptime_seconds"] for disk in sample(6350, "thermal")["disks"]] == [6230, 6230]

    write(policy, "30\n")
    write(work / "sdc-timer-error", "")
    new_timer = sample(6380, "thermal")
    assert [disk["timer_state"] for disk in new_timer["disks"]] == ["applied", "retry"]
    assert new_timer["disks"][1]["energy"]["timer_failures"] == 1
    timer_calls = len([line for line in command_log() if line.startswith("-s ")])
    assert sample(6410, "thermal")["disks"][1]["timer_state"] == "retry"
    assert len([line for line in command_log() if line.startswith("-s ")]) == timer_calls
    (work / "sdc-timer-error").unlink()
    assert [disk["timer_state"] for disk in sample(6680, "thermal")["disks"]] == ["applied", "applied"]
    # Rotation and ordinary power observations cannot authorize an acquisition
    # while an applied ATA timer is waiting for the disk to go to standby.
    commands_before = command_log()
    quiet = sample(6890, "thermal")["disks"][0]
    assert quiet["sampled_uptime_seconds"] == 6230 and quiet["energy"]["mode"] == "ata-native", quiet
    assert quiet["energy"]["smart_refresh"] == "quiet" and quiet["energy"]["smart_deferred"] > 0
    assert command_log() == commands_before
    power_before = len(command_log(power=True))
    sample(6892)
    assert len(command_log(power=True)) == power_before  # cron fell in the same sampling cycle
    # Flush activity restarts the quiet window but is not evidence that a
    # service transferred data.
    write(members[0] / "stat", "1 0 0 0 2 0 0 0 0 0 0 0 0 0 0 1 0\n")
    flushed = sample(6920, "thermal")["disks"][0]["energy"]
    assert flushed["quiet_seconds"] == 0 and flushed["last_activity_uptime_seconds"] is None
    write(work / "sdb-mode", "standby\n")
    assert [disk["power_state"] for disk in sample(8210, "thermal")["disks"]] == ["standby", "spinning"]
    assert command_log() == commands_before
    # Safety fallback is only for a disk that remains spinning after its own
    # timer plus the observation grace period. It cannot wake its peer.
    still_spinning = sample(8540, "thermal")["disks"]
    assert [disk["energy"]["smart_refresh"] for disk in still_spinning] == ["standby", "acquired"]
    assert command_log() == commands_before + [f"-H -A -l error -l selftest {work}/dev/sdc"]
    write(work / "sdc-mode", "standby\n")
    assert [disk["power_state"] for disk in sample(8570, "thermal")["disks"]] == ["standby", "standby"]
    write(work / "sdb-mode", "healthy\n")
    observed_wake = sample(8600)["disks"][0]
    assert observed_wake["energy"]["observed_wakes"] == 1 and observed_wake["energy"]["last_wake_cause"] == "unknown"
    assert observed_wake["energy"]["smart_refresh"] == "acquired"
    assert observed_wake["sampled_uptime_seconds"] == 8600
    write(members[0] / "stat", "12 0 0 0 2 0 0 0 0 0 0 0 0 0 0 0 0\n")
    resumed = sample(8630, "thermal")
    assert [disk["power_state"] for disk in resumed["disks"]] == ["spinning", "standby"]
    assert resumed["disks"][0]["sampled_uptime_seconds"] == 8600
    assert resumed["disks"][0]["energy"]["last_activity_uptime_seconds"] == 8630
    write(members[0] / "stat", "13 0 0 0 2 0 0 0 0 0 0 0 0 0 0 0 0\n")
    assert sample(8660, "thermal")["disks"][0]["sampled_uptime_seconds"] == 8600
    write(work / "sdb-mode", "sleep\n")
    assert sample(8690, "thermal")["disks"][0]["power_state"] == "unknown"
    write(work / "sdb-mode", "healthy\n")
    write(work / "sdb-exit", "0\n")
    write(work / "sdb-output", "\n".join([
        "SMART overall-health self-assessment test result: PASSED",
        "194 Temperature_Celsius 0x0022 100 090 000 Old_age Always - 35",
    ]) + "\n")
    write(members[0] / "stat", "14 0 0 0 2 0 0 0 0 0 0 0 0 0 0 0 0\n")
    write(marker, "")
    warmed = sample(8900, "thermal")["disks"][0]
    assert warmed["temperature_c"] == 35 and warmed["sampled_uptime_seconds"] == 8900
    marker.unlink()
    urgent = sample(8930, "thermal")["disks"][0]
    assert urgent["energy"]["quiet_seconds"] == 30 and urgent["sampled_uptime_seconds"] == 8930
    (work / "sdb-output").unlink()

    # Two additional SATA devices on the verified PCI controller, independent
    # of the old member/p3 contract. The fixture never issues a real SMART command.
    controller = work / "sys/devices/mock/7042"
    write(controller / "vendor", "0x11ab\n")
    write(controller / "device", "0x7042\n")
    driver = work / "sys/bus/pci/drivers/sata_mv"
    driver.mkdir(parents=True)
    (controller / "driver").symlink_to(driver)
    for role, name in ((3, "sdd"), (4, "sde")):
        disk_path = controller / f"ata{role}/host/target/0:0:0:0/block/{name}"
        write(disk_path / "stat", "1 0 0 0 2 0 0 0 0 0 0 0 0 0 0 0 0\n")
        write(disk_path / "diskseq", f"{20 + role}\n")
        write(disk_path / "size", "3907029168\n")
        write(disk_path / "device/model", f"WD20EARX {role}\n")
        write(disk_path / "device/wwid", f"naa.50014ee20123000{role}\n")
        write(disk_path / "device/power/runtime_status", "active\n")
        write(disk_path / f"{name}1/partition", "1\n")
        (disk_path / f"{name}1/holders").mkdir()
        write(work / "sys/class/block/md42/md/level", "raid1\n")
        (disk_path / f"{name}1/holders/md42").symlink_to(work / "sys/class/block/md42")
        (work / "sys/block" / name).symlink_to(disk_path)
        write(work / "dev" / name, "")
        write(work / f"{name}-mode", "healthy\n")
    usb = work / "sys/devices/mock/ehci/usb1/1-1/block/sda/sda1"
    write(usb / "partition", "1\n")
    (block_ids / "8:1").symlink_to(usb)
    write(mountinfo, managed_mount + "48 2 8:1 / / ro - ext4 /dev/sda1 ro\n")
    write(work / "state/storage-events/fixture", "fixture\n")
    (work / "state/storage-events").chmod(0o700)

    def readings(now, epoch, reallocated=2, crc=7, status=0, failed=False, pending=0, uncorrectable=0,
                 outcome="Completed without error", history=""):
        write(work / "epoch", f"{epoch}\n")
        write(work / "sdd-mode", "healthy\n")
        write(work / "sdd-exit", f"{status}\n")
        write(work / "sdd-output", "\n".join([
            "SMART overall-health self-assessment test result: " + ("FAILED!" if failed else "PASSED"),
            f"  5 Reallocated_Sector_Ct 0x0033 200 200 140 Pre-fail Always - {reallocated}",
            "  9 Power_On_Hours 0x0032 100 100 000 Old_age Always - 10234",
            "188 Command_Timeout 0x0032 100 100 000 Old_age Always - 65537 2 1",
            "194 Temperature_Celsius 0x0022 100 090 000 Old_age Always - 48 (Min/Max 16/50)",
            f"197 Current_Pending_Sector 0x0012 200 200 000 Old_age Always - {pending}",
            f"198 Offline_Uncorrectable 0x0010 200 200 000 Old_age Offline - {uncorrectable}",
            f"199 UDMA_CRC_Error_Count 0x003e 200 200 000 Old_age Always - {crc}",
            "ATA Error Count: 3",
            f"# 1 Extended offline {outcome}       00%     10200         -{history}",
        ]) + "\n")
        report = sample(now, "thermal")
        return report, next(row for row in report["disks"] if row["name"] == "sdd")

    # Seed the on-device history format to check migration of known metrics.
    identity = hashlib.sha256(b"naa.50014ee201230003").hexdigest()
    write(work / "run/revival-smart-trends/history.tsv", f"w{identity} 1699395000 31 1 0 0\n")
    write(secondary, "smart-long\n")
    write(secondary.parent / "resources", " 23 24\n")
    reserved = sample(8970)["disks"]
    assert reserved[0]["energy"]["smart_refresh"] != "maintenance"
    assert reserved[2]["energy"]["smart_refresh"] == "maintenance"
    write(work / "sde-mode", "standby\n")
    before = len(command_log())
    report, first = readings(9000, 1700000000)
    assert first["sampled_uptime_seconds"] == 9000
    assert not any(line.endswith("/dev/sde") for line in command_log()[before:])
    secondary.unlink()
    write(work / "sde-mode", "healthy\n")
    assert len(report["disks"]) == 4 and report["system_device"] == "/dev/sda", report
    assert first["identity"] == identity and first["capacity_bytes"] == 2_000_398_934_016, first
    assert first["bay"] is None and first["ata_port"] == "ata3" and first["raid_membership"] == "md42"
    diagnostics = first["diagnostics"]
    assert diagnostics["health"] == "attention" and diagnostics["firmware"] == "passed"
    assert diagnostics["evidence"] == ["reallocated-sectors", "sata-crc-historical"], diagnostics
    assert diagnostics["self_test"] == {"result": "passed", "lifetime_hours": 10200}
    assert diagnostics["error_count"] == 3 and first["temperature_c"] == 48
    assert next(item for item in diagnostics["attributes"] if item["id"] == 188)["raw"] == "65537 2 1"
    assert first["reallocated_sectors"] == 2
    assert next(item for item in diagnostics["trends"] if item["id"] == 5)["delta_7d"] == 1
    assert f"23 sdd spinning 9000 48 passed attention - {identity}" in (run_directory / "protection-input").read_text()

    _, crc_changed = readings(9300, 1700000300, reallocated=3, crc=8, status=64)
    assert "sata-crc" in crc_changed["diagnostics"]["evidence"]
    assert "smart-log-errors" in crc_changed["diagnostics"]["evidence"]
    assert crc_changed["diagnostics"]["health"] == "attention"
    _, changed = readings(9600, 1700000600, reallocated=8, crc=8, pending=1, uncorrectable=2)
    assert changed["diagnostics"]["health"] == "degrading"
    assert "reallocation-increasing" in changed["diagnostics"]["evidence"]
    assert "pending-sectors" in changed["diagnostics"]["evidence"]
    assert "uncorrectable-sectors" in changed["diagnostics"]["evidence"]
    assert next(item for item in changed["diagnostics"]["trends"] if item["id"] == 5)["accelerating"]
    durable = work / "state/storage-events/smart-diagnostics.tsv"
    assert len([line for line in durable.read_text().splitlines() if identity in line]) == 1

    # Historical return-code bits and the sentinel values from timeout / SAT
    # must not obscure a confirmed firmware failure or forge a new sample.
    _, failed = readings(9900, 1700000900, status=136, failed=True)
    assert failed["diagnostics"]["health"] == "critical" and failed["last_smart_state"] == "failed"
    failed_identities = work / "state/storage-events/smart-failed-identities"
    assert failed_identities.read_text() == f"{identity}\n"
    write(work / "sdd-mode", "standby\n")
    suspended = next(item for item in sample(11800, "thermal")["disks"] if item["name"] == "sdd")
    assert suspended["diagnostics"]["health"] == "critical" and suspended["power_state"] == "standby"
    assert suspended["diagnostics"]["freshness"] == "stale"
    assert f"23 sdd standby - - failed critical - {identity}" in (run_directory / "protection-input").read_text()
    _, timed_out = readings(12100, 1700001200, status=124)
    assert timed_out["state"] == "unavailable" and timed_out["diagnostics"]["health"] == "critical"
    assert f"23 sdd spinning - - failed critical - {identity}" in (run_directory / "protection-input").read_text()

    replaced_disk = (work / "sys/block/sdd").resolve()
    # A new boot loses the runtime cache and can assign a different diskseq.
    shutil.rmtree(run_directory)
    write(replaced_disk / "diskseq", "29\n")
    write(work / "sdd-mode", "standby\n")
    rebooted = next(item for item in sample(60, "start")["disks"] if item["name"] == "sdd")
    assert rebooted["diagnostics"]["health"] == "critical"
    assert rebooted["diagnostics"]["evidence"] == ["firmware-failure-retained"]
    assert f"29 sdd standby - - failed critical - {identity}" in (run_directory / "protection-input").read_text()
    _, first_pass = readings(90, 1700001400)
    assert first_pass["diagnostics"]["health"] == "critical" and first_pass["diagnostics"]["firmware"] == "passed"
    assert failed_identities.read_text() == f"{identity}\n"
    _, next_pass = readings(330, 1700001640)
    assert next_pass["diagnostics"]["health"] == "attention" and next_pass["last_smart_state"] == "warning"
    assert not failed_identities.read_text()

    assert "self-test-log-errors" in failed["diagnostics"]["evidence"]
    for index, (outcome, status, result, evidence, health) in enumerate((
        ("Reserved", 0, "unknown", None, "good"),
        ("Reserved", 128, "unknown", "self-test-log-errors", "degrading"),
        ("Completed: read failure", 128, "failed", "self-test-failed", "degrading"),
        ("Fatal or unknown error", 128, "incomplete", "self-test-incomplete", "degrading"),
        ("Interrupted (host reset)", 128, "aborted", "self-test-log-errors", "attention"),
        ("Completed without error", 128, "passed", "self-test-log-errors", "attention"),
        ("Completed without error", 0, "passed", "self-test-history", "attention"),
    )):
        before = len(command_log())
        history = "\n# 2 Short offline Completed: read failure 90% 10200 125" if index == 6 else ""
        _, row = readings(630 + index * 300, 1700001940 + index * 300, status=status, reallocated=0, crc=0,
                          outcome=outcome, history=history)
        detail = row["diagnostics"]
        assert detail["self_test"] == {"result": result, "lifetime_hours": 10200}, detail
        assert detail["evidence"] == ([evidence] if evidence else []) and detail["health"] == health, detail
        assert sum(line.endswith("/dev/sdd") for line in command_log()[before:]) == 1
    write(replaced_disk / "diskseq", "30\n")
    write(replaced_disk / "device/wwid", "naa.50014ee201230004\n")
    write(work / "sdd-mode", "standby\n")
    replaced = next(item for item in sample(630, "thermal")["disks"] if item["name"] == "sdd")
    assert replaced["identity"] is None and replaced["sampled_uptime_seconds"] is None
    assert replaced["diagnostics"]["health"] == "unknown" and replaced["temperature_c"] is None

    # RAID1 reads can be serviced by just one spinning member. A cron sample
    # can see the completed read before the thermal sampler gets the lock.
    def array_reads(completed, flushes=0, in_flight=0):
        write(array / "stat", f"{completed} 0 0 0 0 0 0 0 {in_flight} 0 0 0 0 0 0 {flushes} 0\n")

    def fan_request(now, level="full"):
        stable = HERE.parent / "thermal-autonomy/stable"
        result = subprocess.run(
            [busybox, "sh", "-c", '''
                . "$1/fan-sensors.sh"
                . "$1/fan-policy.sh"
                run=$2 sys=$3 md=$4 production=0
                fan_curve_configure 27 27 45 35 48 38 50 40
                hdd0= hdd1=
                if ! fan_cached_pair "$5"; then hdd0= hdd1=; fi
                fan_target "$6" 30091 "$hdd0" "$hdd1" normal
            ''', "sh", stable, work / "run", work / "sys", array / "md", str(now), level],
            capture_output=True, text=True, check=True,
        )
        return result.stdout.strip()

    shutil.rmtree(run_directory)
    write(work / "interval", "30\n")
    write(work / "sdb-mode", "healthy\n")
    write(work / "sdc-mode", "healthy\n")
    array_reads(50)
    write(work / "sys/class/block/md42/stat", "1 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0\n")
    sample(670, "thermal")  # The timer update defers the first SMART read.
    seeded = sample(700, "thermal")["disks"][:2]
    assert [disk["power_state"] for disk in seeded] == ["spinning", "spinning"]
    assert all(disk["temperature_c"] == 31 for disk in seeded)
    assert fan_request(700) == "high"
    array_reads(50, flushes=1)
    write(work / "sys/class/block/md42/stat", "1000 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0\n")
    quiet = sample(1020, "thermal")["disks"][:2]
    assert all(disk["energy"]["smart_refresh"] == "quiet" for disk in quiet)
    assert fan_request(1020, "low") == "medium"

    # A reset of either counter discards the activity witness, even if a
    # previous sampler saw a read within the handoff window.
    array_reads(51)
    sample(1050)
    array_reads(1)
    rollover = sample(1080, "thermal")["disks"][:2]
    assert all(disk["energy"]["smart_refresh"] == "quiet" for disk in rollover)
    assert fan_request(1080) == "full"

    array_reads(2)
    sample(1110)
    write(array / "diskseq", "21\n")
    write(work / "run/revival-raid-write.owner", "21 9:7 01234567:89abcdef:01234567:89abcdef mock-fs 44\n")
    array_reads(100)
    new_array = sample(1140, "thermal")["disks"][:2]
    assert all(disk["energy"]["smart_refresh"] == "quiet" for disk in new_array)
    assert fan_request(1140) == "full"

    array_reads(101)
    write(members[0] / "stat", "15 0 0 0 2 0 0 0 0 0 0 0 0 0 0 1 0\n")
    observed = sample(1170)["disks"][:2]
    assert observed[0]["energy"]["last_activity_uptime_seconds"] == 1170
    assert observed[1]["energy"]["last_activity_uptime_seconds"] is None
    refreshed = sample(1200, "thermal")["disks"][:2]
    assert [disk["sampled_uptime_seconds"] for disk in refreshed] == [1200, 1200]
    assert [disk["energy"]["last_activity_uptime_seconds"] for disk in refreshed] == [1170, None]
    assert fan_request(1200) == "high"

    array_reads(102)
    sample(1430)
    active = sample(1505)["disks"][:2]
    assert all(disk["sampled_uptime_seconds"] == 1200 for disk in active)
    assert fan_request(1505) == "full"
    array_reads(102, in_flight=1)
    sample(1510, "thermal")
    assert fan_request(1510) == "full"
    array_reads(102)
    expired = sample(1520, "thermal")["disks"][:2]
    assert all(disk["energy"]["smart_refresh"] == "quiet" for disk in expired)
    assert fan_request(1520, "medium") == "medium"
    cached = (run_directory / "thermal").read_text().splitlines()[1:]
    assert all(row.endswith(" 3060") for row in cached), cached
    write(marker, "")
    sample(1521, "thermal")
    assert fan_request(1521) == "full"
    marker.unlink()

    write(work / "sdc-mode", "standby\n")
    array_reads(111)
    command_count = len(command_log())
    standby = sample(1540, "thermal")["disks"][:2]
    assert [disk["sampled_uptime_seconds"] for disk in standby] == [1540, 1200]
    assert standby[1]["power_state"] == "standby"
    assert not any(line.endswith("/dev/sdc") for line in command_log()[command_count:])
    assert fan_request(1540) == "high"

    write(work / "sdc-mode", "healthy\n")
    write(work / "sdc-exit", "0\n")
    write(work / "sdc-output", "SMART overall-health self-assessment test result: PASSED\n"
          "194 Temperature_Celsius 0x0022 100 090 000 Old_age Always - 40\n")
    hot = sample(1570, "thermal")["disks"][1]
    assert hot["sampled_uptime_seconds"] == 1570 and hot["temperature_c"] == 40
    assert fan_request(1570) == "full"

    installed = work / "image"
    cron = installed / "etc/cron/crontabs/root"
    write(cron, "# existing\n")
    for _ in range(2):
        subprocess.run(["sh", HERE / "install-storage-health.sh", installed], check=True)
    assert cron.read_text().splitlines() == [
        "# existing", "*/5 * * * * /usr/sbin/revival-storage-health sample",
    ]
    assert (installed / "etc/init.d/S43revival-storage-health").stat().st_mode & stat.S_IXUSR


def bbl_samples(work, md, sample, commands):
    """Same G13 logical interval after reassembly. Also test a missing peer."""
    role = md / "rd0"
    peer = md / "rd1"
    bad = role / "bad_blocks"
    pending = role / "unacknowledged_bad_blocks"
    write(work / "sdb-mode", "standby\n")
    write(work / "sdc-mode", "standby\n")
    stamp = 50

    def observe(expected, state="warning"):
        nonlocal stamp
        raid = sample(stamp, "thermal")["raid"]
        stamp += 45
        assert raid["state"] == state and raid["bbl"] == {**CLEAR_BBL, **expected}, raid
        assert not commands(), commands()

    observed = dict(status="risk", affected=1, sectors=[1920, 0])
    write(role / "state", "in_sync,write_error,want_replacement\n")
    write(bad, "".join(f"{32768+128*i} 128\n" for i in range(15)))
    observe(dict(observed, flags=[3, 0]))
    write(role / "state", "in_sync\n")
    write(bad, "32768 512\n33280 512\n33792 512\n34304 384\n")
    observe(observed)
    write(pending, "32768 128\n")
    observe(dict(observed, pending=[128, 0]))
    write(pending, "")
    write(peer / "bad_blocks", "34680 24\n")
    observe(dict(status="overlap", affected=3, sectors=[1920, 24], overlap=8))
    write(peer / "bad_blocks", "")
    write(md / "degraded", "1\n")
    write(md / "sync_action", "recover\n")
    peer.rename(md / "detached")
    write(role / "state", "in_sync,write_error\n")
    observe(dict(observed, flags=[1, 0], unknown=2), "degraded")
    (md / "detached").rename(peer)
    write(md / "degraded", "0\n")
    write(md / "sync_action", "idle\n")
    write(role / "state", "in_sync\n")
    write(bad, "")
    pending.unlink()
    observe(dict(status="unknown", unknown=1), "unavailable")
    write(pending, "")
    assert "raid healthy" not in (work / "notices").read_text()
    observe({}, "healthy")
    assert (work / "notices").read_text().count("raid healthy") == 1
    # Shell compatibility path without the helper cannot claim clear.
    (work / "bbl").unlink()
    assert sample(stamp, "sample")["raid"]["bbl"] == dict(CLEAR_BBL, status="unknown", unknown=3)


def trend_windows(busybox):
    history = HERE / "storage-policy/storage-smart-history.awk"
    now = 1700000000
    records = [
        f"wfixture {now - 30 * 86400 - 10} 25 4 0 0",
        f"wfixture {now - 7 * 86400 - 10} 26 6 0 0",
        f"wfixture {now - 86400 - 10} 29 9 0 0",
        f"wother {now - 100} 99 555 1 1",
    ]

    def values(current):
        probe = subprocess.run(
            [busybox, "awk", "-v", f"now={now}", "-v", "identity=wfixture",
             "-v", f"metrics=31 {current} null null null 0 0 null", "-f", history],
            input="\n".join(records) + "\n", check=True, text=True, capture_output=True,
        )
        return next(metric for metric in json.loads(probe.stdout.splitlines()[1]) if metric["id"] == 5)

    increasing = values(10)
    assert [increasing[key] for key in ("delta", "delta_24h", "delta_7d", "delta_30d")] == [1, 1, 4, 6]
    replaced = values(2)
    assert all(replaced[key] is None for key in ("delta_24h", "delta_7d", "delta_30d"))
    assert replaced["initial"] == 2 and not replaced["accelerating"]


def readwrite_polling(work, busybox):
    source = (HERE / "revival-raid-read-write").read_text()
    for deployed, fixture in (
        ("id -u", "printf 0"),
        ("rw_owner=/run/", f"rw_owner={work}/run/"),
        ("/usr/sbin/revival-storage-health-c", f"{work}/bin/bbl"),
        ("disk=/sys/class/block/md0", f"disk={work}/sys/class/block/md0"),
        ("array=/dev/md0", f"array={work}/dev/md0"),
        ('[ -b "$array" ]', '[ -f "$array" ]'),
        ("/proc/self/mountinfo", f"{work}/proc/self/mountinfo"),
        ("/proc/fs/ext4/md0/options", f"{work}/proc/fs/ext4/md0/options"),
        ("/sys/fs/ext4/md0/errors_count", f"{work}/sys/fs/ext4/md0/errors_count"),
        ("/usr/sbin/revival-thermal ready", 'test ! -e "$W/thermal-unready"'),
        ("mdadm --detail", f"{work}/bin/metadata mdadm --detail"),
        ('blkid "$array"', f'{work}/bin/metadata blkid "$array"'),
        ("if sleep 1 && verify_owned_mount", f"if {work}/bin/sleep 1 && verify_owned_mount"),
        ("logger -t revival-raid-watch", f"{work}/bin/logger -t revival-raid-watch"),
    ):
        assert deployed in source, deployed
        source = source.replace(deployed, fixture)
    script = work / "rw"
    write(script, source)
    write(work / "bin/bbl", """#!/bin/sh
test "$1:$2" = "bbl:$W/sys/class/block/md0/md" || exit 4
if test -f "$W/bbl-rc"; then exit "$(cat "$W/bbl-rc")"; fi
exit 0
""", 0o700)
    write(work / "bin/metadata", """#!/bin/sh
printf '%s\n' "$1" >>"$W/metadata-reads"
case "$1" in
    mdadm) printf '%s\n' MD_UUID=mock-uuid ;;
    blkid) printf '%s\n' 'UUID="mock-fs"' ;;
esac
""", 0o700)
    write(work / "run/revival-raid-write.owner", "7 9:0 mock-uuid mock-fs 81\n")
    write(work / "dev/md0", "")
    sys = work / "sys/class/block/md0"
    for path, value in {
        "diskseq": "7", "dev": "9:0", "md/level": "raid1", "md/metadata_version": "1.0",
        "md/raid_disks": "2", "md/degraded": "0", "md/sync_action": "idle",
        "md/resync_start": "none", "md/reshape_position": "none", "md/array_state": "clean",
    }.items():
        write(sys / path, value + "\n")
    mount = work / "proc/self/mountinfo"
    write(mount, "81 1 9:0 / /srv/revival/data rw - ext4 /dev/md0 rw\n")
    write(work / "proc/fs/ext4/md0/options", "rw\nerrors=remount-ro\n")
    write(work / "sys/fs/ext4/md0/errors_count", "0\n")

    def status(action, code, *arguments):
        result = subprocess.run([busybox, "sh", script, action, *arguments],
                                env={"PATH": "/usr/bin:/bin", "W": str(work)},
                                capture_output=True, text=True, timeout=5)
        assert result.returncode == code, result
        return result

    for code in (3, 4, 127):
        write(work / "bbl-rc", str(code))
        for mode in ("status", "cached-status", "live-status"):
            assert "check=member_bad_blocks" in status(mode, 1).stderr
    (work / "bbl-rc").unlink()
    status("cached-status", 0)
    assert not (work / "metadata-reads").exists()
    write(sys / "md/array_state", "write-pending\n")
    status("cached-status", 0)
    assert not (work / "metadata-reads").exists()
    status("status", 0)
    assert (work / "metadata-reads").read_text().splitlines() == ["mdadm", "blkid"]
    write(work / "thermal-unready", "")
    status("cached-status", 3)
    (work / "thermal-unready").unlink()
    write(work / "sys/fs/ext4/md0/errors_count", "1\n")
    status("cached-status", 1)
    write(work / "sys/fs/ext4/md0/errors_count", "0\n")
    write(mount, "82 1 9:0 / /srv/revival/data rw - ext4 /dev/md0 rw\n")
    status("cached-status", 1)
    write(mount, "81 1 9:0 / /srv/revival/data rw - ext4 /dev/md0 rw\n")
    write(sys / "diskseq", "8\n")
    status("cached-status", 1)
    write(sys / "diskseq", "7\n")
    write(sys / "md/degraded", "1\n")
    status("cached-status", 1)
    assert (work / "metadata-reads").read_text().splitlines() == ["mdadm", "blkid"]
    write(work / "bin/logger", '#!/bin/sh\nprintf "%s\\n" "$4" >>"$W/watch-log"\n', 0o700)
    write(work / "bin/sleep", """#!/bin/sh
set -eu
[ "$1" = 1 ]
printf '%s\\n' retry >>"$W/retries"
if [ -f "$W/recovery-value" ]; then
    mv "$W/recovery-value" "$W/sys/class/block/md0/md/degraded"
fi
""", 0o700)
    assert "check=degraded" in status("watch-status", 1).stderr
    assert not (work / "retries").exists()
    write(sys / "md/degraded", "")
    write(work / "recovery-value", "0\n")
    status("watch-status", 0)
    assert (work / "retries").read_text().splitlines() == ["retry"]
    assert (work / "watch-log").read_text().splitlines() == [
        "write_guard_failed check=degraded result=1", "read_recovered check=degraded",
    ]
    (sys / "md/degraded").unlink()
    status("watch-status", 1)
    assert (work / "retries").read_text().splitlines() == ["retry", "retry"]
    assert (work / "watch-log").read_text().splitlines()[-1] == "write_guard_failed check=degraded result=5"
    write(sys / "md/degraded", "0\n")
    write(mount, "82 1 9:0 / /srv/revival/data rw - ext4 /dev/md0 rw\n")
    assert "check=mount_view" in status("watch-status", 1).stderr
    assert (work / "retries").read_text().splitlines() == ["retry", "retry"]
    startup_owner = "7 9:0 mock-uuid mock-fs 81"
    write(work / "run/revival-raid-write.owner", "7 9:0 mock-uuid mock-fs 82\n")
    status("watch-status", 0)
    assert "check=startup_owner" in status("watch-status", 1, startup_owner).stderr
    write(mount, "81 1 9:0 / /srv/revival/data rw - ext4 /dev/md0 rw\n")
    write(work / "run/revival-raid-write.owner", startup_owner + "\n")
    write(sys / "md/sync_action", "check\n")
    write(sys / "md/mismatch_cnt", "0\n")
    status("watch-status", 0, startup_owner)
    status("live-status", 0)
    status("cached-status", 1)
    status("status", 1)
    for path, invalid, check in (
        (sys / "diskseq", "8\n", "diskseq"),
        (sys / "md/array_state", "readonly\n", "array_state"),
        (sys / "md/mismatch_cnt", "", "mismatch_cnt"),
        (mount, "82 1 9:0 / /srv/revival/data rw - ext4 /dev/md0 rw\n", "mount_view"),
        (work / "sys/fs/ext4/md0/errors_count", "1\n", "errors_count"),
    ):
        valid = path.read_text()
        write(path, invalid)
        assert f"check={check}" in status("live-status", 1).stderr
        write(path, valid)
    write(work / "thermal-unready", "")
    status("live-status", 3)
    (work / "thermal-unready").unlink()
    watch_log = (work / "watch-log").read_text()
    write(sys / "md/mismatch_cnt", "8\n")
    assert "check=mismatch_cnt" in status("live-status", 1).stderr
    assert (work / "watch-log").read_text() == watch_log
    assert "check=mismatch_cnt" in status("watch-status", 1, startup_owner).stderr
    write(sys / "md/mismatch_cnt", "0\n")
    for action in ("repair", "recover", "resync", "reshape", "frozen"):
        write(sys / "md/sync_action", action + "\n")
        assert "check=sync_action" in status("watch-status", 1, startup_owner).stderr
        assert "check=sync_action" in status("live-status", 1).stderr
    write(sys / "md/sync_action", "check\n")
    write(sys / "md/degraded", "1\n")
    assert "check=degraded" in status("watch-status", 1, startup_owner).stderr
    assert "check=degraded" in status("live-status", 1).stderr
    assert (work / "retries").read_text().splitlines() == ["retry", "retry"]
    assert (work / "metadata-reads").read_text().splitlines() == ["mdadm", "blkid"]


if __name__ == "__main__":
    busybox = shutil.which("busybox")
    if busybox is None:
        raise SystemExit("BusyBox is required.")
    with tempfile.TemporaryDirectory(prefix="revival-storage-health-") as directory:
        exercise(Path(directory), busybox)
        exercise(Path(directory) / "wakes", busybox, wakes=True)
        exercise(Path(directory) / "residual", busybox, bbl=True)
        readwrite_polling(Path(directory) / "readwrite", busybox)
    trend_windows(busybox)
    print("PASS managed MD identity, four HDDs, guarded SMART and trends, cache, alerts, bounded standby, packaging")
