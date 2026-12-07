#!/usr/bin/env python3
"""Build the ARMv5 chassis Qcontrol and verify its serial contract over a PTY."""

import argparse
from hashlib import sha256
import importlib.util
import os
from pathlib import Path
import pty
import select
import shlex
import shutil
import subprocess
import tempfile
import time


HERE = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location("checkpoint", HERE / "test-checkpoint.py")
CHECKPOINT = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(CHECKPOINT)


def check_serial(work, args):
    master, slave = pty.openpty()
    try:
        binary = CHECKPOINT.build_qcontrol(work, args.archive, args.host, os.ttyname(slave), chassis=True)
        qcontrol = [args.qemu, "-cpu", "arm926", binary, "--direct", "-c", CHECKPOINT.PROFILE]
        denied = (("chassis-poll", "off"), ("chassis-poll", "keep", "extra"),
                  ("fanspeed", "low"), ("watchdog", "off"), ("wol", "on"))
        for command in denied:
            result = subprocess.run([*qcontrol, *command], capture_output=True, timeout=3)
            assert result.returncode != 0 and not select.select([master], [], [], 0)[0], command
        for signal, request, events, status in (
            ("keep", b"5", b"\x40\x40\x73\x76", "indicator=unchanged fan=fault power=2"),
            ("ok", b"5V", b"\x74", "indicator=submitted fan=normal power=0"),
            ("fault", b"5T", b"", "indicator=submitted fan=unknown power=0"),
            ("alarm", b"5TP", b"\x75", "indicator=submitted fan=unknown power=0"),
        ):
            with subprocess.Popen([*qcontrol, "chassis-poll", signal],
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE) as process:
                received = bytearray()
                while len(received) < len(request):
                    assert select.select([master], [], [], 2)[0], "PIC command timed out"
                    received.extend(os.read(master, 64))
                assert received == request, received.hex()
                if events:
                    os.write(master, events)
                output, errors = process.communicate(timeout=3)
                assert process.returncode == 0, errors.decode()
                assert output.decode().strip() == "REVIVAL_PIC_EVENT read=sampled " + status, output
                assert not select.select([master], [], [], 0)[0], "unexpected extra PIC output"
        subprocess.run([*qcontrol, "fanspeed", "full"], check=True, timeout=3)
        CHECKPOINT.expect_byte(master, b"5")
        assert not (work / "qcontrol-run").exists()
    finally:
        os.close(master)
        os.close(slave)
    print("PASS ARM926 PTY full speed first, bounded PIC sampling, scoped LED and buzzer, rejected unapproved commands")


def check_worker(work):
    run = work / "run"
    sensor_dir = work / "sys/class/thermal/thermal_zone0"
    sensor_dir.mkdir(parents=True)
    (sensor_dir / "type").write_text("kirkwood_thermal\n")
    (sensor_dir / "temp").write_text("40000\n")
    status = work / "status"
    status.write_text("normal\n")
    actions = work / "actions"
    actuator = work / "actuator"
    actuator.write_text(f"""#!/bin/sh
set -eu
test "$4" = chassis-poll
printf '%s\n' "$5" >>{shlex.quote(str(actions))}
case "$5" in keep) indication=unchanged ;; *) indication=submitted ;; esac
printf 'REVIVAL_PIC_EVENT read=sampled indicator=%s fan=%s power=0\n' \
    "$indication" "$(cat {shlex.quote(str(status))})"
""")
    actuator.chmod(0o700)
    prefix = [HERE / "stable/thermal-service.sh", "--fixture", work / "sys", run, actuator,
              HERE / "stable/thermal-checkpoint.sh"]

    def call(*command):
        return subprocess.run([*prefix, *command], capture_output=True, text=True, timeout=6)

    def wait_for(*command, output):
        for _ in range(35):
            result = call(*command)
            if result.returncode == 0 and output in result.stdout:
                return
            time.sleep(0.15)
        raise AssertionError((command, result))

    def wait_signal(name, count):
        for _ in range(35):
            if actions.read_text().splitlines().count(name) >= count:
                return
            time.sleep(0.15)
        raise AssertionError((name, actions.read_text()))

    try:
        assert call("start", "55000", "indicators").returncode == 0
        assert call("start", "55000").returncode != 0
        wait_for("ready", output="REVIVAL_THERMAL_READY")
        wait_for("chassis", output="fan_last=normal")
        status.write_text("fault\n")
        wait_for("chassis", output="fan_last=fault")
        wait_for("status", output=" pending ")
        assert call("ready").returncode != 0
        time.sleep(1.1)
        status.write_text("unknown\n")
        wait_for("chassis", output="fan=unknown power=0 fan_last=fault")
        assert call("ready").returncode != 0
        assert actions.read_text().splitlines().count("alarm") == 1
        status.write_text("normal\n")
        wait_for("ready", output="REVIVAL_THERMAL_READY")
        runtime = run / "revival-storage-events"
        runtime.mkdir()
        active = runtime / "active-alert"
        acknowledged = runtime / "alert-acknowledged"
        stamp = int(float(Path("/proc/uptime").read_text().split()[0]))
        acknowledged_id = "1" * 32
        acknowledged.write_text(acknowledged_id + "\n")
        prior_faults = actions.read_text().splitlines().count("fault")
        active.write_text(f"v2 {stamp} warning disk-degrading 2 {acknowledged_id}\n")
        wait_signal("fault", prior_faults + 1)
        assert actions.read_text().splitlines().count("alarm") == 1
        new_id = "2" * 32
        active.write_text(f"v2 {stamp} error smart-failure 2 {new_id}\n")
        wait_signal("alarm", 2)
        assert (runtime / "alert-signaled").read_text() == new_id + "\n"
        assert call("stop").returncode == 0
        assert call("start", "55000", "indicators").returncode == 0
        wait_signal("fault", prior_faults + 2)
        assert actions.read_text().splitlines().count("alarm") == 2
        prior_ok = actions.read_text().splitlines().count("ok")
        active.unlink()
        wait_signal("ok", prior_ok + 1)
    finally:
        assert call("stop").returncode == 0
    assert call("chassis").returncode != 0
    print("PASS existing thermal owner samples PIC, latches fault and sends one buzzer request per episode")
    print("PASS acknowledged and previously signaled storage episodes retain red LED without sounding again")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("host", type=Path)
    parser.add_argument("--qemu", default="qemu-arm")
    parser.add_argument("--output", type=Path, help="write the verified ARMv5 build to a new file")
    args = parser.parse_args()
    args.archive = args.archive.resolve()
    args.host = args.host.resolve()
    with tempfile.TemporaryDirectory(prefix="revival-chassis-") as temp:
        fixture = Path(temp) / "fixture"
        fixture.mkdir()
        check_serial(fixture, args)
        worker = Path(temp) / "worker"
        worker.mkdir()
        check_worker(worker)
        if args.output:
            production = Path(temp) / "production"
            production.mkdir()
            binary = CHECKPOINT.build_qcontrol(production, args.archive, args.host, chassis=True)
            subprocess.run([args.qemu, "-cpu", "arm926", binary, "--version"], check=True, timeout=3)
            with binary.open("rb") as source, args.output.open("xb") as output:
                shutil.copyfileobj(source, output)
            args.output.chmod(0o755)
            print(f"SHA-256 {sha256(args.output.read_bytes()).hexdigest()}  {args.output.name}")


if __name__ == "__main__":
    main()
