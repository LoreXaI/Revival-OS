#!/usr/bin/env python3
"""Test the full-speed checkpoint with the patched ARMv5 Qcontrol and a PTY."""

import argparse
import fcntl
from hashlib import sha256
import os
from pathlib import Path
import pty
import select
import shlex
import signal
import shutil
import subprocess
import tempfile
import time

import pexpect

HERE = Path(__file__).resolve().parent
PROFILE = HERE / "qcontrol-fan.lua"
CHECKPOINT = HERE / "thermal-checkpoint.sh"
SERVICE = HERE / "thermal-service.sh"
SOURCE_SHA256 = "75178363eaf67b0ad2089da666deebf3b76fd37aa4134b79ee3b8a83e7d7151b"
FULL_SPEED = b"\x35"


def run(args, **kwargs):
    return subprocess.run(args, check=True, timeout=35, **kwargs)


def build_qcontrol(work, archive, host, device=None, chassis=False, fan_trial=False):
    if sha256(archive.read_bytes()).hexdigest() != SOURCE_SHA256:
        raise ValueError("Qcontrol source archive differs from the revision in use")
    checkout = work / "qcontrol"
    checkout.mkdir()
    run(["tar", "-xJf", archive, "--strip-components=1", "-C", checkout])
    patches = sorted((HERE.parent / "package/revival-qcontrol").glob("*.patch"))
    patches.append(HERE / "qcontrol-ts41x-fan-only.patch")
    if chassis or fan_trial:
        patches.append(HERE / "qcontrol-ts41x-chassis.patch")
    if fan_trial:
        patches.append(HERE / "qcontrol-ts41x-fan-trial.patch")
        patches.append(HERE / "qcontrol-ts41x-power-button.patch")
    for patch in patches:
        with patch.open("rb") as source:
            run(["patch", "-s", "-p1"], stdin=source, cwd=checkout)
    if device is not None:
        ts41x = checkout / "ts41x.c"
        original = ts41x.read_text()
        tty_lookup = 'qnap_serial_open("/dev/ttyS1")'
        if original.count(tty_lookup) != 1 or not device.startswith("/dev/pts/"):
            raise ValueError("the lab accepts a newly allocated pseudo-terminal only")
        ts41x.write_text(original.replace(tty_lookup, f'qnap_serial_open("{device}")'))
    compiler = host / "bin/arm-linux-gcc"
    sysroot = Path(subprocess.check_output([compiler, "-print-sysroot"], text=True).strip())
    env = os.environ | {
        "PATH": f"{host / 'bin'}:{os.environ['PATH']}",
        "CC": str(compiler),
        "PKG_CONFIG": str(host / "bin/pkg-config"),
        "PKG_CONFIG_SYSROOT_DIR": str(sysroot),
        "PKG_CONFIG_LIBDIR": str(sysroot / "usr/lib/pkgconfig"),
    }
    if device is not None:
        env["CPPFLAGS"] = f'-DQCONTROL_RUNTIME_DIR=\\"{work / "qcontrol-run"}\\"'
    target = "qcontrol-static"
    run(["make", "-s", "LUA_PC=lua", "LDFLAGS=-static", target], cwd=checkout, env=env)
    binary = checkout / target
    run([host / "bin/arm-linux-strip", binary])
    return binary


def expect_byte(master, value):
    if not select.select([master], [], [], 2)[0] or os.read(master, 64) != value:
        raise ValueError(f"unexpected PIC request (wanted {value!r})")


def observe(guard, state, sensor, reading, outcome="submitted"):
    marker = f"REVIVAL_THERMAL_CHECK {state} full-write={outcome} sensor={sensor} mC={reading}"
    result = guard.expect_exact([marker, pexpect.EOF, pexpect.TIMEOUT])
    if result != 0:
        raise ValueError(f"checkpoint did not reach {marker!r}: {guard.before[-1000:]}")


def verify_uart_guard(work):
    report = work / "serial-report"
    guard = work / "check-uart"
    script = CHECKPOINT.read_text().replace("/proc/tty/driver/serial", str(report))
    for device, serial, status in (
        ("/dev/null", "1: uart:16550A mmio:0x00000000F1012100 irq:28\n", 0),
        ("/dev/null", "0: uart:16550A mmio:0xF1012100 irq:28\n", 1),
        ("/dev/null", "1: uart:16550A mmio:0xF1012000 irq:28\n", 1),
        (str(report), "1: uart:16550A mmio:0xF1012100 irq:28\n", 1),
    ):
        guard.write_text(script.replace("/dev/ttyS1", device))
        report.write_text(serial)
        result = subprocess.run(["sh", guard, "--check-uart"], timeout=3)
        if result.returncode != status:
            raise ValueError("UART1 device type or MMIO guard failed")
    print("PASS UART1 guard accepts line 1 and exact MMIO only for a character device")


def verify(work, opts):
    master, slave = pty.openpty()
    guard = None
    try:
        binary = build_qcontrol(work, opts.archive, opts.host, os.ttyname(slave))
        qcontrol = [opts.qemu, "-cpu", "arm926", str(binary)]
        prefix = [*qcontrol, "--direct", "-c", str(PROFILE)]
        run([*prefix, "fanspeed", "full"], capture_output=True)
        expect_byte(master, FULL_SPEED)
        for command in (("fanspeed", "high"), ("fanspeed", "stop"), ("watchdog", "off"), ("statusled", "red")):
            denied = subprocess.run([*prefix, *command], capture_output=True, timeout=8)
            if denied.returncode == 0 or select.select([master], [], [], 0.1)[0]:
                raise ValueError(f"unapproved command accepted: {command[0]}")
        if (work / "qcontrol-run").exists():
            raise ValueError("the direct operation must leave no actuator socket")
        print("PASS ARM926 Qcontrol writes exactly 0x35; speed reduction, watchdog and LED rejected")

        actuator = work / "actuator"
        actuator.write_text("#!/bin/sh\nexec " + shlex.join(qcontrol) + ' "$@"\n')
        actuator.chmod(0o700)
        fixture = work / "sys"
        zone = fixture / "class/thermal/thermal_zone0"
        zone.mkdir(parents=True)
        (zone / "type").write_text("kirkwood_thermal\n")
        temp = zone / "temp"
        temp.write_text("40000\n")
        runtime = work / "run"
        runtime.mkdir()
        args = ["55000", "--fixture", str(fixture), str(runtime), str(actuator)]
        guard = pexpect.spawn(str(CHECKPOINT), args, timeout=10, encoding="utf-8", echo=False)
        observe(guard, "pending", "ok", "40000")
        expect_byte(master, FULL_SPEED)
        observe(guard, "observed", "ok", "40000")
        expect_byte(master, FULL_SPEED)
        duplicate = subprocess.run([CHECKPOINT, *args], capture_output=True, text=True, timeout=8)
        if duplicate.returncode == 0 or "already-running" not in duplicate.stdout:
            raise ValueError("parallel supervisor access not rejected")
        print("PASS full-speed request then two valid SoC samples; second supervisor refused")

        temp.write_text("55000\n")
        observe(guard, "pending", "high", "55000")
        expect_byte(master, FULL_SPEED)
        temp.unlink()
        observe(guard, "pending", "missing", "-")
        expect_byte(master, FULL_SPEED)
        temp.write_text("125001\n")
        observe(guard, "pending", "invalid", "-")
        expect_byte(master, FULL_SPEED)
        temp.write_text("41000\n")
        observe(guard, "pending", "ok", "41000")
        expect_byte(master, FULL_SPEED)
        observe(guard, "observed", "ok", "41000")
        expect_byte(master, FULL_SPEED)
        print("PASS high, missing and invalid samples clear observations; two fresh samples recover")

        os.close(master)
        master = -1
        observe(guard, "pending", "ok", "41000", "failed")
        guard.kill(signal.SIGTERM)
        guard.expect_exact("REVIVAL_THERMAL_CHECK pending stopped")
        guard.expect(pexpect.EOF)
        print("PASS disconnected PTY with valid sensor stays pending; stop invalidates observations")
    finally:
        if guard is not None:
            guard.close(force=True)
        if master >= 0:
            os.close(master)
        os.close(slave)


def verify_service(work, opts):
    master, slave = pty.openpty()
    fixture = work / "sys"
    zone = fixture / "class/thermal/thermal_zone0"
    zone.mkdir(parents=True)
    (zone / "type").write_text("kirkwood_thermal\n")
    temp = zone / "temp"
    temp.write_text("40000\n")
    runtime = work / "run"
    runtime.mkdir()
    actuator = work / "actuator"
    service, checkpoint = SERVICE, CHECKPOINT
    if opts.service_root:
        service = opts.service_root / "usr/sbin/revival-thermal"
        checkpoint = opts.service_root / "usr/libexec/revival/thermal/thermal-checkpoint.sh"

    def manage(*args, code=0, marker=""):
        result = subprocess.run(
            [service, "--fixture", fixture, runtime, actuator, checkpoint, *args],
            capture_output=True, text=True, timeout=15,
        )
        if result.returncode != code or marker not in result.stdout + result.stderr:
            raise ValueError(f"service {args!r}: {result.returncode} {result.stdout!r} {result.stderr!r}")
        return result.stdout

    def wait_for(marker):
        for _ in range(50):
            if marker in manage("status"):
                return
            time.sleep(0.2)
        raise ValueError(f"service never reported {marker!r}")

    try:
        binary = build_qcontrol(work, opts.archive, opts.host, os.ttyname(slave))
        manage("status", code=1, marker="pending stopped")
        manage("start", "bad", code=2, marker="invalid STOP_MC")
        manage("start", "55000", code=1, marker="qcontrol-unavailable")
        manage("status", code=1, marker="pending stopped")
        with (runtime / "revival-ts41x-thermal.lock").open("wb") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            manage("start", "55000", code=1, marker="actuator-busy")
            manage("stop", marker="pending stopped")
            if select.select([master], [], [], 0)[0]:
                raise ValueError("invalid or blocked startup sent a PIC request")

        qcontrol = [opts.qemu, "-cpu", "arm926", str(binary)]
        actuator.write_text("#!/bin/sh\nexec " + shlex.join(qcontrol) + ' "$@"\n')
        actuator.chmod(0o700)
        manage("start", "55000", marker="full-write=submitted")
        manage("start", "55000", marker="full-write=submitted")
        manage("start", "56000", code=1, marker="different-threshold-already-running")
        wait_for("observed full-write=submitted sensor=ok mC=40000")
        temp.write_text("55000\n")
        wait_for("pending full-write=submitted sensor=high mC=55000")
        manage("stop", marker="pending stopped")
        manage("status", code=1, marker="pending stopped")
        manage("stop", marker="pending stopped")
        requests = bytearray()
        while select.select([master], [], [], 0)[0]:
            requests.extend(os.read(master, 64))
        if len(requests) < 3 or requests != FULL_SPEED * len(requests):
            raise ValueError(f"invalid service PIC requests: {requests.hex()}")
        if select.select([master], [], [], 1.2)[0]:
            raise ValueError("service sent a PIC request after stop")
        print("PASS manual service start, same-threshold idempotence, exclusive UART and cooperative stop")

        os.close(master)
        master = -1
        temp.write_text("40000\n")
        manage("start", "55000", marker="pending full-write=failed sensor=ok")
        manage("status", marker="pending full-write=failed sensor=ok")
        manage("stop", marker="pending stopped")
        manage("status", code=1, marker="pending stopped")
        print("PASS invalid input, missing actuator, occupied lock and disconnected-PTY service states")
    finally:
        try:
            manage("stop")
        finally:
            if master >= 0:
                os.close(master)
            os.close(slave)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("host", type=Path)
    parser.add_argument("--qemu", default="qemu-arm")
    parser.add_argument("--service-root", type=Path, help="test service scripts installed by the Buildroot package")
    parser.add_argument("--review-output", type=Path, help="build a private static userspace review bundle after testing")
    opts = parser.parse_args()
    opts.archive, opts.host = opts.archive.resolve(), opts.host.resolve()
    with tempfile.TemporaryDirectory(prefix="revival-thermal-") as work:
        verify_uart_guard(Path(work))
        verify(Path(work), opts)
        service_work = Path(work) / "service"
        service_work.mkdir()
        verify_service(service_work, opts)
        if opts.review_output:
            build = Path(work) / "review"
            build.mkdir()
            binary = build_qcontrol(build, opts.archive, opts.host)
            run([opts.qemu, "-cpu", "arm926", binary, "-V"])
            os.umask(0o077)
            opts.review_output.mkdir()
            for source, name in ((binary, "qcontrol"), (PROFILE, PROFILE.name), (CHECKPOINT, CHECKPOINT.name)):
                shutil.copyfile(source, opts.review_output / name)
            (opts.review_output / "qcontrol").chmod(0o700)
            (opts.review_output / CHECKPOINT.name).chmod(0o700)
            rows = [f"{sha256(file.read_bytes()).hexdigest()}  {file.name}\n"
                    for file in sorted(opts.review_output.iterdir())]
            (opts.review_output / "SHA256SUMS").write_text("".join(rows))
