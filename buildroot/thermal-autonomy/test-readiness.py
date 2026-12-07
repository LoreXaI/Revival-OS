#!/usr/bin/env python3
"""Exercise readiness and the real-board startup gate with local fixtures only."""

import fcntl
import os
from pathlib import Path
import subprocess
import tempfile
import time


HERE = Path(__file__).resolve().parent
SERVICE = HERE / "thermal-service.sh"
CHECKPOINT = HERE / "thermal-checkpoint.sh"
STARTUP = HERE.parent / "full-system/revival-raid-startup"
THERMAL_STARTUP = HERE / "stable/S36revival-thermal"
HEALTHY = "observed full-write=submitted sensor=ok mC=35100"


def executable(path, source):
    path.write_text(source)
    path.chmod(0o700)


def verify_ready(work):
    run = work / "run"
    runtime = run / "revival-thermal"
    runtime.mkdir(parents=True)
    zone = work / "sys/class/thermal/thermal_zone0"
    zone.mkdir(parents=True)
    (zone / "type").write_text("kirkwood_thermal\n")
    sensor = zone / "temp"
    sensor.write_text("35100\n")
    actuator = work / "actuator"
    executable(actuator, '#!/bin/sh\ntest "${5:-}" = full\n')
    args = [SERVICE, "--fixture", work / "sys", run, actuator, CHECKPOINT]

    def manage(*command, expected=0):
        result = subprocess.run([*args, *command], capture_output=True, text=True, timeout=12)
        if result.returncode != expected:
            raise AssertionError((command, result.returncode, result.stdout, result.stderr))
        return result.stdout + result.stderr

    def publish(status, stamp):
        (runtime / "state").write_text(f"REVIVAL_THERMAL_CHECK {status} uptime_s={stamp}\n")

    def wait_for(report):
        for _ in range(25):
            if report in manage("status"):
                return
            time.sleep(0.2)
        raise AssertionError(report)

    (runtime / "threshold").write_text("55000\n")
    now = int(float(Path("/proc/uptime").read_text().split()[0]))
    worker_lock = runtime / "worker.lock"
    actuator_lock = run / "revival-ts41x-thermal.lock"
    with worker_lock.open("wb") as worker, actuator_lock.open("wb") as lock:
        fcntl.flock(worker, fcntl.LOCK_EX)
        fcntl.flock(lock, fcntl.LOCK_EX)
        manage("ready", expected=1)
        for status, stamp in (
            (HEALTHY.replace("observed", "pending"), now),
            (HEALTHY.replace("submitted", "failed"), now),
            (HEALTHY.replace("sensor=ok", "sensor=missing"), now),
            (HEALTHY.replace("35100", "55000"), now),
            (HEALTHY, now - 20), (HEALTHY, now + 20), (HEALTHY, "bad"), (HEALTHY, "-1"),
        ):
            publish(status, stamp)
            manage("ready", expected=1)
        publish(HEALTHY, now)
        assert "REVIVAL_THERMAL_READY mC=35100" in manage("ready")
        (runtime / "stop").touch()
        manage("ready", expected=1)
        (runtime / "stop").unlink()
        fcntl.flock(lock, fcntl.LOCK_UN)
        manage("ready", expected=1)
    manage("ready", expected=1)

    try:
        manage("start", "55000")
        wait_for(HEALTHY)
        manage("ready")
        sensor.write_text("55000\n")
        wait_for("pending full-write=submitted sensor=high")
        manage("ready", expected=1)
    finally:
        manage("stop")
    manage("ready", expected=1)
    print("PASS ready requires healthy fresh samples and both locks, rejects pending, bad age, stop and worker loss")


def verify_startup_gate(work):
    work.mkdir()
    source = STARTUP.read_text()
    paths = {
        "/var/lib/revival-state/raid-startup": "policy", "/run/revival-raid-startup.owner": "owner",
        "/run/revival-raid-startup.lock": "startup.lock", "/sys/class/block/md0": "md0",
        "/proc/mdstat": "mdstat", "/usr/sbin/revival-state": "state", "/usr/sbin/revival-thermal": "thermal",
        "/sys/firmware/devicetree/base/compatible": "compatible",
    }
    for original, name in paths.items():
        if original not in source:
            raise AssertionError(original)
        source = source.replace(original, str(work / name))
    source = source.replace('$3==0', f'$3=={os.getuid()}')
    executable(work / "startup", source)
    executable(work / "id", "#!/bin/sh\nprintf '0\\n'\n")
    executable(work / "state", '#!/bin/sh\ntest "$1" = require\n')
    executable(work / "modprobe", f'#!/bin/sh\nprintf "%s\\n" "$1" >>{work / "modules"}\nexit 1\n')
    (work / "compatible").write_bytes(b"qnap,ts419\0marvell,kirkwood\0")
    (work / "mdstat").write_text("unused devices: <none>\n")
    environment = dict(os.environ, PATH=f"{work}:{os.environ['PATH']}")

    def start(expected):
        result = subprocess.run([work / "startup", "start"], env=environment, capture_output=True, text=True)
        if result.returncode != expected:
            raise AssertionError((result.returncode, result.stdout, result.stderr))
        return result.stderr

    start(0)
    policy = work / "policy"
    policy.write_text("readonly 12345678:12345678:12345678:12345678 12345678-1234-1234-1234-123456789012 DISK-A DISK-B\n")
    policy.chmod(0o600)
    assert "thermal readiness is required" in start(1)
    executable(work / "thermal", "#!/bin/sh\nprintf 'pending\\n'\nexit 1\n")
    assert "thermal readiness is required" in start(1)
    assert not (work / "modules").exists()
    executable(work / "thermal", '#!/bin/sh\ntest "$1" = ready\n')
    assert "Kirkwood PCIe module unavailable" in start(1)
    assert (work / "modules").read_text() == "pci_mvebu\n"
    print("PASS QNAP storage gate leaves default off and requires ready before loading storage modules")


def verify_thermal_startup(work):
    work.mkdir()
    source = THERMAL_STARTUP.read_text()
    for original, name in (("/var/lib/revival-state/thermal-startup", "policy"),
                           ("/var/lib/revival-state/chassis-startup", "chassis"),
                           ("/run/revival-thermal-startup", "owner"),
                           ("/usr/sbin/revival-thermal", "thermal"), ("/usr/sbin/revival-state", "state")):
        source = source.replace(original, str(work / name))
    source = source.replace('$3==0', f'$3=={os.getuid()}')
    executable(work / "start", source)
    executable(work / "state", f'#!/bin/sh\ntest "$1" = require && test -e {work / "verified"}\n')
    calls = work / "calls"
    executable(work / "thermal", f'#!/bin/sh\nprintf "%s\\n" "$*" >>{calls}\n')
    for action in ("start", "stop"):
        subprocess.run([work / "start", action], check=True)
    policy = work / "policy"
    policy.write_text("55000\n")
    policy.chmod(0o600)
    result = subprocess.run([work / "start", "start"], capture_output=True, text=True)
    assert result.returncode == 1 and "state partition could not be verified" in result.stderr
    assert not calls.exists()
    (work / "verified").touch()
    subprocess.run([work / "start", "start"], check=True)
    assert (work / "owner").exists()
    subprocess.run([work / "start", "stop"], check=True)
    assert not (work / "owner").exists()
    assert calls.read_text() == "start 55000\nready\nstop\n"
    print("PASS S36 remains disabled without policy and starts only from verified state")

    chassis = work / "chassis"
    chassis.write_text("observe\n")
    chassis.chmod(0o600)
    calls.unlink()
    subprocess.run([work / "start", "start"], check=True)
    subprocess.run([work / "start", "stop"], check=True)
    assert calls.read_text() == "start 55000 observe\nready\nstop\n"

    calls.unlink()
    chassis.chmod(0o644)
    result = subprocess.run([work / "start", "start"], capture_output=True, text=True, check=True)
    assert "Continuing with the full-speed fan-only profile" in result.stderr
    subprocess.run([work / "start", "stop"], check=True)
    assert calls.read_text() == "start 55000\nready\nstop\n"
    print("PASS S36 accepts the optional root-owned chassis policy and rejects permissive mode")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="revival-thermal-ready-") as temp:
        work = Path(temp)
        verify_ready(work)
        verify_startup_gate(work / "startup")
        verify_thermal_startup(work / "thermal-startup")
