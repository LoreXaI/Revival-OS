#!/usr/bin/env python3
"""Test fan hysteresis, the guardian and adaptive startup without real devices."""

import os
from pathlib import Path
import signal
import subprocess
import tempfile
import time

STABLE = Path(__file__).resolve().parent / "stable"


def policy():
    subprocess.run([
        "sh", "-s", "--", STABLE / "fan-policy.sh",
    ], text=True, check=True, input=r'''
set -eu
. "$1"
check() {
    result=$1; shift
    [ "$(fan_target "$@")" = "$result" ]
}
check medium medium 43999 34 34
check high medium 44000 22 22
check high medium 31000 35 22
check full high 50000 23 24
check full medium 31000 22 40
check full full 46001 22 22
check high full 46000 37 37
check high high 41001 33 33
check medium high 41000 33 33
check medium medium 35001 27 27
check medium medium 35000 28 27
check low medium 35000 27 27
check low low 37999 29 29
check medium low 38000 29 29
check medium low 32000 30 29
check high low 44000 22 22
check full low 31000 23 ''
check full medium 31000 23 ''
check full medium - 23 23
check full medium 0 23 23
check medium low 31000 quiet:23 23 normal
check medium medium 31000 quiet:23 quiet:24 normal
check high full 31000 quiet:23 23 normal
check medium high 31000 quiet:23 23 normal
check full medium 44000 quiet:23 23 normal
check full medium 31000 quiet:35 23 normal
check full medium 31000 quiet:23 35 normal
check full medium 31000 quiet:23 23 fault
check full medium 31000 quiet:23 23 unknown
check full medium 31000 quiet:23 '' normal
! fan_curve_configure 35 27 35 30 44 35 50 40
! fan_curve_configure 35 27 38 30 44 35 51 40
! fan_curve_configure 35 27 38 30 44 35 50 41
fan_curve_configure 34 26 37 29 42 34 49 39
check low medium 34000 26 26
check medium low 37000 26 26
check high medium 42000 26 26
check high high 39001 26 26
check full high 38000 26 39
check high full 45000 36 36
check full low 31000 23 ''
fan_level=full fan_pending= fan_since=0
fan_update_level high 10
fan_update_level high 69
[ "$fan_level" = full ]
fan_update_level high 70
[ "$fan_level" = high ]
fan_update_level medium 71
fan_update_level high 100
fan_update_level medium 103
fan_update_level medium 162
[ "$fan_level" = high ]
fan_update_level medium 163
[ "$fan_level" = medium ]
fan_update_level low 164
fan_update_level low 223
[ "$fan_level" = medium ]
fan_update_level low 224
[ "$fan_level" = low ]
fan_update_level full 225
[ "$fan_level" = full ]
''')
    print("PASS exact temperature boundaries, immediate upshifts, delayed downshifts and missing inputs")


def guardian(root):
    actuator = root / "actuator"
    action = root / "action"
    actuator.write_text(f'#!/bin/sh\ntest "$4 $5" = "fanspeed full"\nprintf full > "{action}"\n')
    actuator.chmod(0o700)
    result = subprocess.run([
        "sh", STABLE / "fan-guardian.sh", root, actuator, root / "profile",
        "sh", "-c", 'kill -KILL "$$"',
    ], capture_output=True, text=True, timeout=8)
    assert result.returncode != 0 and action.read_text() == "full", result
    print("PASS the guardian requests full after SIGKILL of its child")


def standby(root):
    (root / "revival-raid-write.owner").write_text("verified\n")
    (root / "uptime").write_text("240.0 10.0\n")
    (root / "revival-storage-health").mkdir()
    for disk, identity in (("sda", 10), ("sdb", 11)):
        (root / disk).mkdir()
        (root / disk / "diskseq").write_text(f"{identity}\n")
    checkpoint = (STABLE / "thermal-checkpoint.sh").read_text()
    sample = checkpoint[checkpoint.index("adaptive_sample() {"):checkpoint.index("\nprevious_ok=0")]
    sample = sample.replace("</proc/uptime", '<"$run/uptime"')
    script = r'''
set -eu
. "$1"
run=$2
. "$3"
. "$4"
thermal_sample() { status=ok; reading=33000; }
fan_raid_healthy() { return 0; }
sample_chassis() { [ "$1" = "$fan_level" ]; }
fan_disk_path() {
    case "$1" in 0) printf '%s\n' "$run/sda" ;; 1) printf '%s\n' "$run/sdb" ;; esac
}
publish_sample() {
    printf '%s\n%s\n%s\n' "$1" "$2" "$3" >"$run/revival-storage-health/thermal"
    next_disk=0 next_disk_cache=0
}
production=0
pic_fan=normal fan_pending= fan_since=0 next_disk=0
fan_level=low
publish_sample 240 '0 sda 10 standby null null' '1 sdb 11 standby null null'
adaptive_sample
test "$hdd0 $hdd1 $fan_level" = '30 30 medium'
publish_sample 240 '0 sda 10 spinning 24 240' '1 sdb 11 spinning 26 240'
adaptive_sample
test "$hdd0 $hdd1" = '24 26'
publish_sample 240 '0 sda 10 standby 24 240' '1 sdb 11 standby 26 240'
adaptive_sample
test "$hdd0 $hdd1" = '24 26'
publish_sample 240 '0 sda 10 spinning 43 240' '1 sdb 11 standby 26 240'
adaptive_sample
test "$fan_level" = full
publish_sample 240 '0 sda 10 standby 43 240' '1 sdb 11 standby 26 240'
adaptive_sample
test "$hdd0 $hdd1 $fan_level" = '43 26 full'
publish_sample 240 '0 sda 10 spinning 24 240' '1 sdb 11 unknown 26 240'
fan_level=low
adaptive_sample
test "$hdd0$hdd1$fan_level" = full
printf '541.0 10.0\n' >"$run/uptime"
publish_sample 541 '0 sda 10 spinning 24 240' '1 sdb 11 spinning 26 528'
adaptive_sample
test "$hdd0$hdd1$fan_level" = full
fan_level=low
publish_sample 541 '0 sda 10 spinning 24 240 600' '1 sdb 11 spinning 26 528 -'
adaptive_sample
test "$hdd0 $hdd1 $fan_level" = 'quiet:24 26 medium'
pic_fan=fault
adaptive_sample
test "$hdd0$hdd1$fan_level" = full
pic_fan=normal
fan_level=medium
publish_sample 541 '0 sda 10 spinning 24 240 541' '1 sdb 11 spinning 26 528 -'
adaptive_sample
test "$hdd0$hdd1$fan_level" = full
publish_sample 465 '0 sda 10 spinning 24 240 600' '1 sdb 11 spinning 26 450 -'
adaptive_sample
test "$hdd0$hdd1$fan_level" = full
publish_sample 541 '0 sda 10 spinning null 240 600' '1 sdb 11 spinning 26 528 -'
adaptive_sample
test "$hdd0$hdd1$fan_level" = full
publish_sample 541 '0 sda 9 standby 24 531' '1 sdb 11 standby 26 528'
adaptive_sample
test "$hdd0$hdd1$fan_level" = full
publish_sample 541 '0 sda 10 spinning 24 531' '1 sdb 11 spinning 26 528'
adaptive_sample
test "$hdd0 $hdd1" = '24 26'
mkdir "$run/revival-storage-protection"
printf 'full\n' >"$run/revival-storage-protection/cooling"
publish_sample 541 '0 sda 10 spinning 24 240 600' '1 sdb 11 spinning 26 528 -'
fan_level=medium
adaptive_sample
test "$fan_level" = full
printf 'full extra\n' >"$run/revival-storage-protection/cooling"
publish_sample 541 '0 sda 10 spinning 24 531' '1 sdb 11 spinning 26 528'
fan_level=low
adaptive_sample
test "$fan_level" = low
'''
    adapted = root / "sample.sh"
    adapted.write_text(sample)
    subprocess.run(["sh", "-s", "--", STABLE / "fan-policy.sh", root, adapted, STABLE / "fan-sensors.sh"],
                   input=script, text=True, check=True)
    print("PASS thermal cache, standby, bounded quiet fallback, expired samples, member identity and full on faults")


def guardian_inflight(root):
    runtime = root / "revival-thermal"
    runtime.mkdir(parents=True)
    (runtime / "chassis-mode").write_text("adaptive\n")
    actuator = root / "actuator"
    actuator.write_text('''#!/bin/sh
set -eu
if [ "$4" = chassis-poll ]; then
    printf '%s\n' "$$" >"$TEST_RUNTIME/actuator-pid"
    printf 'begin\n' >>"$TEST_RUNTIME/trace"
    while [ ! -e "$TEST_RUNTIME/release" ]; do sleep 0.02; done
    printf 'outgoing\n' >>"$TEST_RUNTIME/trace"
    printf '%s\n' 'REVIVAL_PIC_EVENT read=sampled indicator=unchanged fan=unknown power=0'
else
    test "$4 $5" = 'fanspeed full'
    printf 'fallback\n' >>"$TEST_RUNTIME/trace"
fi
''')
    actuator.chmod(0o700)
    record_pid = 'printf "%s\\n" "$$" >"$TEST_RUNTIME/worker-pid"; exec "$@"'
    with subprocess.Popen([
        "sh", "-c", 'exec 7>"$1"; flock -n 7 || exit; shift; exec "$@"', "worker-lock",
        runtime / "worker.lock", "sh", STABLE / "fan-guardian.sh", root, actuator,
        root / "profile", "sh", "-c", record_pid, "worker",
        STABLE / "thermal-checkpoint.sh", "55000", "--fixture", root / "sys", root,
        actuator, "--service", runtime,
    ], env={**os.environ, "TEST_RUNTIME": str(root)}, stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL) as guardian_process:
        try:
            trace = root / "trace"
            for _ in range(100):
                if trace.is_file() and trace.read_text() == "begin\n":
                    break
                time.sleep(0.01)
            else:
                raise AssertionError("the outgoing transaction never started")
            actuator_pid = int((root / "actuator-pid").read_text())
            actuator_lock = Path(f"/proc/{actuator_pid}/fd/9").resolve(strict=True)
            assert actuator_lock == (root / "revival-ts41x-thermal.lock").resolve()
            os.kill(int((root / "worker-pid").read_text()), signal.SIGKILL)
            for _ in range(100):
                if (runtime / "stop").exists():
                    break
                time.sleep(0.01)
            else:
                raise AssertionError("the guardian did not invalidate thermal readiness")
            assert trace.read_text() == "begin\n", trace.read_text()
            (root / "release").touch()
            assert guardian_process.wait(timeout=8) != 0
            for _ in range(20):
                if len(trace.read_text().splitlines()) >= 3:
                    break
                time.sleep(0.02)
            assert trace.read_text().splitlines() == ["begin", "outgoing", "fallback"], trace.read_text()
        finally:
            (root / "release").touch()
            if guardian_process.poll() is None:
                guardian_process.kill()
    print("PASS guardian waits for an orphaned actuator transaction before requesting full")


def service(root):
    run = root / "run"
    zone = root / "sys/class/thermal/thermal_zone0"
    zone.mkdir(parents=True)
    (zone / "type").write_text("kirkwood_thermal\n")
    (zone / "temp").write_text("31000\n")
    actuator = root / "actuator"
    actuator.write_text('''#!/bin/sh
if [ "$4 $5" = 'fanspeed full' ]; then exit 0; fi
test "$4 $5 $#" = 'chassis-poll keep 5' || exit 1
printf '%s\n' 'REVIVAL_PIC_EVENT read=sampled indicator=unchanged fan=unknown power=0'
''')
    actuator.chmod(0o700)
    command = [STABLE / "thermal-service.sh", "--fixture", root / "sys", run, actuator,
               STABLE / "thermal-checkpoint.sh"]
    try:
        subprocess.run([*command, "start", "55000", "adaptive"], check=True, capture_output=True, timeout=12)
        for _ in range(5):
            result = subprocess.run([*command, "ready"], capture_output=True, timeout=3)
            if result.returncode == 0:
                break
            subprocess.run(["sleep", "1"], check=True)
        assert result.returncode == 0, result
        status = (run / "revival-thermal/state").read_text()
        assert "observed fan-write=submitted sensor=ok" in status and " level=full " in status
    finally:
        subprocess.run([*command, "stop"], check=True, capture_output=True, timeout=12)
    print("PASS no data mount keeps the adaptive worker at full and its readiness remains usable")


if __name__ == "__main__":
    policy()
    with tempfile.TemporaryDirectory(prefix="revival-adaptive-") as directory:
        guardian(Path(directory))
        standby(Path(directory))
        guardian_inflight(Path(directory) / "inflight")
        service(Path(directory) / "service")
