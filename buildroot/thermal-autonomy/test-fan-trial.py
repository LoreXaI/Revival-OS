#!/usr/bin/env python3
"""Verify each scoped fan command and the bounded trial on a local fixture."""

import argparse
from hashlib import sha256
import importlib.util
import os
from pathlib import Path
import pty
import select
import shutil
import subprocess
import tempfile
import termios
import time

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("checkpoint", HERE / "test-checkpoint.py")
checkpoint = importlib.util.module_from_spec(spec)
spec.loader.exec_module(checkpoint)


def transport(work, args):
    master, slave = pty.openpty()
    try:
        binary = checkpoint.build_qcontrol(work, args.archive, args.host, os.ttyname(slave), fan_trial=True)
        prefix = [args.qemu, "-cpu", "arm926", binary, "--direct", "-c", checkpoint.PROFILE]
        for command in (("chassis-poll", "keep", "stop"), ("chassis-poll", "arbitrary", "low"),
                        ("fanspeed", "low"), ("watchdog", "off")):
            result = subprocess.run([*prefix, *command], capture_output=True, timeout=3)
            assert result.returncode and not select.select([master], [], [], 0)[0]
        for command, byte in ((["chassis-poll", "keep", "low"], b"2"),
                              (["chassis-poll", "keep", "medium"], b"3"),
                              (["chassis-poll", "keep", "high"], b"4"), (["fanspeed", "full"], b"5"),
                              (["chassis-poll", "fault", "high"], b"4T"),
                              (["chassis-poll", "alarm", "low"], b"2TP"),
                              (["chassis-poll", "ok", "medium"], b"3V")):
            subprocess.run([*prefix, *command], check=True, capture_output=True, timeout=3)
            checkpoint.expect_byte(master, byte)
        before = termios.tcgetattr(slave)
        denied = (
            ("chassis-poweroff", "0x41"),
            ("chassis-poll", "alarm", "arbitrary", "watch"),
            ("chassis-poll", "keep", "low", "watch", "watch"),
        )
        for command in denied:
            result = subprocess.run([*prefix, *command], capture_output=True, timeout=3)
            assert result.returncode and not select.select([master], [], [], 0)[0], command
        result = subprocess.run([*prefix, "chassis-poweroff"], check=True, capture_output=True, timeout=3)
        checkpoint.expect_byte(master, b"A")
        assert result.stdout == b"" and not select.select([master], [], [], 0)[0]
        assert termios.tcgetattr(slave) == before

        with subprocess.Popen([*prefix, "chassis-poll", "keep", "low", "watch"],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE) as process:
            checkpoint.expect_byte(master, b"2")
            # Late events still fall in the wide window. Noise and fan
            # observations must not end the poll before the power request.
            for event in (b"\x43", b"\x74", b"\x73"):
                os.write(master, event)
                time.sleep(0.4)
                assert process.poll() is None
            start = time.monotonic()
            os.write(master, b"\x40")
            output, err = process.communicate(timeout=3)
            assert process.returncode == 0, err.decode()
            assert time.monotonic() - start < 2.0, "Power request did not end polling"
            assert output == b"REVIVAL_PIC_EVENT read=sampled indicator=unchanged fan=fault power=1\n"
            assert termios.tcgetattr(slave) == before

        with subprocess.Popen([*prefix, "chassis-poll", "keep", "watch"],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE) as process:
            checkpoint.expect_byte(master, b"5")
            start = time.monotonic()
            # More than the short-mode byte budget must not restart or cut
            # the absolute deadline.
            os.write(master, b"\x43" * 70)
            time.sleep(2.5)
            os.write(master, b"\x74")
            output, err = process.communicate(timeout=3)
            assert process.returncode == 0, err.decode()
            assert 4.2 <= time.monotonic() - start < 5.5
            assert output == b"REVIVAL_PIC_EVENT read=sampled indicator=unchanged fan=normal power=0\n"
            assert termios.tcgetattr(slave) == before
    finally:
        os.close(master)
        os.close(slave)
    print("PASS ARMv5 fan commands and one drained QNAP power-off byte, with scoped argument checks")
    print("PASS ARMv5 bounded watch under traffic, immediate Power return and restoration of tty state")


def thermal_fixture(root, scenario, speed):
    def write(name, data, mode=0o600):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(data + "\n")
        path.chmod(mode)
        return path

    write("run/revival-thermal/chassis-mode", "fan-only")
    write("run/revival-thermal/threshold", "55000")
    write("sys/class/thermal/thermal_zone0/type", "kirkwood_thermal")
    write("sys/class/thermal/thermal_zone0/temp", "30000")
    md = "sys/class/block/md0/md"
    for name, data in (("level", "raid1"), ("raid_disks", "2"), ("degraded", "0"), ("sync_action", "idle")):
        write(f"{md}/{name}", data)
    for role, name in enumerate(("sdb", "sdc")):
        disk = f"sys/devices/pci/ata{role}/host/block/{name}"
        part = write(f"{disk}/{name}3/partition", "3").parent
        write(f"{disk}/queue/rotational", "1")
        node = write(f"{md}/rd{role}/state", "in_sync")
        (node.parent / "block").symlink_to(part)
        (root / "sys/block").mkdir(exist_ok=True)
        (root / "sys/block" / name).symlink_to(part.parent)
    write("thermal", '#!/bin/sh\nprintf "thermal %s\\n" "$*" >> "$FIXTURE/actions"', 0o700)
    write("qcontrol", '#!/bin/sh\nprintf "actuator %s\\n" "$5" >> "$FIXTURE/actions"', 0o700)
    write("bin/smartctl", '''#!/bin/sh
if [ -f "$FIXTURE/standby" ]; then exit 90; fi
printf '%s\n' 'SMART overall-health self-assessment test result: PASSED' '194 a b c d e f g h 22' ''', 0o700)
    write("trial", '''#!/bin/sh
printf 'actuator %s\n' "$6" >> "$FIXTURE/actions"
case "$SCENARIO" in
    soc) printf '45000\n' > "$FIXTURE/sys/class/thermal/thermal_zone0/temp" ;;
    standby) touch "$FIXTURE/standby" ;;
    pic) exit 1 ;;
esac
printf 'REVIVAL_PIC_EVENT read=sampled indicator=unchanged fan=unknown power=0\n' ''', 0o700)
    env = os.environ | {"FIXTURE": str(root), "SCENARIO": scenario, "PATH": f"{root / 'bin'}:{os.environ['PATH']}"}
    result = subprocess.run(["sh", HERE / "stable/fan-trial.sh", "--fixture", root, speed], env=env,
                            capture_output=True, text=True, timeout=10, check=True)
    actions = (root / "actions").read_text().splitlines()
    assert actions[:3] == ["thermal ready", "thermal stop", f"actuator {speed}"], actions
    assert actions[-2:] == ["actuator full", "thermal start 55000 fan-only"], actions
    assert "full-profile-restored" in result.stdout
    if scenario:
        why = {"soc": "soc-hot", "standby": "disk-telemetry", "pic": "pic-command"}[scenario]
        assert f"fallback={why}" in result.stdout


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=lambda value: Path(value).resolve())
    parser.add_argument("host", type=lambda value: Path(value).resolve())
    parser.add_argument("--qemu", required=True, type=lambda value: Path(value).resolve())
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="revival-fan-trial-") as directory:
        work = Path(directory)
        transport(work, args)
        for scenario in ("", "soc", "standby", "pic"):
            thermal_fixture(work / (scenario or "deadline"), scenario, "medium" if not scenario else "high")
        print("PASS full mode restored at deadline, high SoC, missing HDD telemetry and failed PIC command")
        target = work / "production"
        target.mkdir()
        binary = checkpoint.build_qcontrol(target, args.archive, args.host, fan_trial=True)
        subprocess.run([args.qemu, "-cpu", "arm926", binary, "--version"], check=True, timeout=3)
        with binary.open("rb") as source, args.output.open("xb") as destination:
            shutil.copyfileobj(source, destination)
        args.output.chmod(0o755)
        print(f"SHA-256 {sha256(args.output.read_bytes()).hexdigest()}")


if __name__ == "__main__":
    main()
