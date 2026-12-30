#!/usr/bin/env python3
"""Build pinned Qcontrol and exercise the isolated 16x2 renderer on an ARM926 PTY."""

import argparse
import fcntl
from hashlib import sha256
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
SOURCE_SHA256 = "75178363eaf67b0ad2089da666deebf3b76fd37aa4134b79ee3b8a83e7d7151b"
BANNERS = {
    "checking": ("Revival OS", "Verifica stato"),
    "quiescing": ("Revival OS", "Attesa arresto"),
    "stopping-services": ("Arresto servizi", "Attendere..."),
    "unmounting-volumes": ("Smontaggio dati", "Attendere..."),
    "volumes-unmounted": ("Volumi smontati", "Verifica finale"),
    "safe-poweroff": ("Fine arresto", "Spegnere il NAS"),
    "rebooting": ("Riavvio", "Attendere..."),
    "error": ("Errore arresto", "Non spegnere"),
}


def build(work, archive, host):
    if sha256(archive.read_bytes()).hexdigest() != SOURCE_SHA256:
        raise ValueError("Qcontrol input differs from the pinned 0.5.7 archive")
    subprocess.run(["tar", "-xJf", archive, "--strip-components=1", "-C", work], check=True, timeout=20)
    package = HERE.parent.parent / "package/revival-qcontrol"
    patches = sorted(package.glob("*.patch")) + [
        HERE / "qcontrol-a125-power-phase.patch",
        HERE / "qcontrol-a125-monitor.patch",
        HERE / "qcontrol-a125-events.patch",
    ]
    for patch in patches:
        with patch.open("rb") as source:
            subprocess.run(["patch", "--batch", "--fuzz=0", "-s", "-p1"], cwd=work, stdin=source, check=True, timeout=10)
    compiler = host / "bin/arm-linux-gcc"
    sysroot = subprocess.check_output([compiler, "-print-sysroot"], text=True).strip()
    env = os.environ | {
        "PATH": f"{host / 'bin'}:{os.environ['PATH']}",
        "CC": str(compiler),
        "PKG_CONFIG": str(host / "bin/pkg-config"),
        "PKG_CONFIG_SYSROOT_DIR": sysroot,
        "PKG_CONFIG_LIBDIR": f"{sysroot}/usr/lib/pkgconfig",
    }
    def link(name):
        subprocess.run(["make", "-B", "-s", "LUA_PC=lua", "LDFLAGS=-static", "qcontrol-static"],
                       cwd=work, env=env, check=True, timeout=40)
        binary = work / name
        subprocess.run([host / "bin/arm-linux-strip", "-o", binary, work / "qcontrol-static"],
                       check=True, timeout=10)
        return binary

    binary = link("qcontrol-events")
    # Keep the host's /run entirely outside the PTY exercise.
    header = work / "lcd-events.h"
    text = header.read_text()
    assert text.count('#define LCD_RUN "/run"') == 1
    header.write_text(text.replace('#define LCD_RUN "/run"', '#define LCD_RUN "./monitor"'))
    return binary, link("qcontrol-pty")


def replay_pair(path):
    # B2 binaries, current Lua profile including the three mirror labels.
    release, test = path / "qcontrol-events", path / "qcontrol-pty"
    for file, pin in (
        (release, "e2731b9f3574f2e6c2c0ed65846bb2aeffb268e14544af76cb65277060360c4c"),
        (test, "58d4efeaa21a238f751b9a1556fee873b15026317ee0193b6d3f834bf7fc562d"),
        (HERE / "a125-monitor.lua", "59241cc19b19e2993da7dfe26bb9260525909c0dd97004911fc0d3f15cd034e3"),
    ):
        if sha256(file.read_bytes()).hexdigest() != pin:
            raise ValueError(f"Unexpected LCD B2 input: {file.name}")
    return release, test


def verify_staging(work, binary, monitor):
    root = work / "staging"
    runtime = root / "usr/libexec/revival/chassis"
    init = root / "etc/inittab"
    init.parent.mkdir(parents=True)
    installer = ["sh", HERE / "install-lcd.sh", root]
    # The PTY twin must not enter production, even when it can draw all screens.
    getty = "ttyS0::respawn:/sbin/getty 1200 ttyS0 # GENERIC_SERIAL\n"
    init.write_text(getty)
    result = subprocess.run([*installer, monitor], capture_output=True, timeout=5)
    assert result.returncode and init.read_text() == getty and not runtime.exists()
    init.write_text("ttyS0::respawn:/sbin/getty 1200 ttyS0\n")
    result = subprocess.run([*installer, binary], capture_output=True, timeout=5)
    assert result.returncode and not runtime.exists()
    init.write_text(getty)
    subprocess.run([*installer, binary], check=True, timeout=5)
    assert not init.read_bytes()
    for source, target, mode in ((binary, "qcontrol-lcd", 0o755), (HERE / "a125-monitor.lua", "a125-monitor.lua", 0o644)):
        assert (runtime / target).read_bytes() == source.read_bytes()
        assert (runtime / target).stat().st_mode & 0o7777 == mode
    print("PASS offline LCD installation, PTY binary and conflicting UART0 rejected")


def verify_serial(work, ld, qemu):
    master, slave = pty.openpty()
    try:
        before = termios.tcgetattr(slave)
        profile = work / "pty.lua"
        profile.write_text((HERE / "a125-power.lua").read_text().replace("/dev/ttyS0", os.ttyname(slave)))
        command = [qemu, "-cpu", "arm926", ld, "--direct", "-c", profile]
        for disallowed in (("lcd-power-phase", "arbitrary"), ("lcd-power-phase", "error", "extra"),
                           ("lcd-line0", "manual"), ("fanspeed", "full"), ("lcd-reset",)):
            rejected = subprocess.run([*command, *disallowed], capture_output=True, timeout=3)
            assert rejected.returncode != 0, (disallowed, rejected)
            assert not select.select([master], [], [], 0)[0], disallowed

        def read_exact(size):
            received = b""
            while len(received) < size:
                assert select.select([master], [], [], 2)[0], received
                received += os.read(master, size - len(received))
            return received

        for phase, lines in BANNERS.items():
            with subprocess.Popen([*command, "lcd-power-phase", phase], stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE) as worker:
                assert read_exact(2) == b"M\x06", phase
                configured = termios.tcgetattr(slave)
                assert configured[4:6] == [termios.B1200, termios.B1200], configured
                os.write(master, b"S\x05")
                os.write(master, b"\x00\x00")
                expected = b"".join(
                    b"M\x0c" + bytes((index, 16)) + value.encode("ascii").ljust(16)
                    for index, value in enumerate(lines)
                )
                assert len(expected) == 40 and read_exact(43) == expected + b"M\x5e\x01", phase
                _, errors = worker.communicate(timeout=3)
                assert worker.returncode == 0, errors
                assert termios.tcgetattr(slave) == before
                assert not select.select([master], [], [], 0)[0], phase
        for response in (b"", b"S", b"\x61\x05\x00\x00", b"S\xfb\x00\x00"):
            with subprocess.Popen([*command, "lcd-power-phase", "safe-poweroff"], stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE) as worker:
                assert read_exact(2) == b"M\x06"
                if response:
                    os.write(master, response)
                worker.communicate(timeout=3)
                assert worker.returncode != 0 and termios.tcgetattr(slave) == before, response
                assert not select.select([master], [], [], 0)[0], response
    finally:
        os.close(slave)
        os.close(master)
    print("PASS pinned ARM Qcontrol, A125 recognition, 1200 baud, eight exact banners and denied/partial/no reply")


def verify_monitor(work, binary, qemu):
    fixture = work / "monitor"
    panel = fixture / "revival-lcd"
    power = fixture / "revival-orderly-power"
    thermal = fixture / "revival-thermal"
    storage = fixture / "revival-storage-health"
    events = fixture / "revival-storage-events"
    for directory in (panel, power, thermal, storage, events):
        directory.mkdir(parents=True, mode=0o700)
    boot = "b15bbd22-ce5b-466d-b275-2c3cfe176f18"
    (fixture / "boot-id").write_text(boot + "\n")
    (fixture / "uptime").write_text("300.92 290.12\n")
    (fixture / "release").write_text("1.0-stable-lcd\n")
    (fixture / "interface").write_text("eth0 192.168.50.50 dhcp\n")
    (fixture / "addresses").write_text("2: eth0 inet 192.168.50.50/24 scope global\n")
    (thermal / "state").write_text(
        "REVIVAL_THERMAL_CHECK observed fan-write=submitted sensor=ok mC=40250 level=medium uptime_s=295\n"
    )
    def disk_snapshot(timestamp, first="standby", second="standby", smart="healthy"):
        temporary = storage / "status.test"
        temporary.write_text(
            f'{{"schema":1,"uptime_seconds":{timestamp},"raid":{{"state":"healthy","degraded":0,"sync_action":"idle"}},'
            f'"disks":[{{"name":"sda","power_state":"{first}","last_smart_state":"{smart}"}},'
            f'{{"name":"sdb","power_state":"{second}","last_smart_state":"healthy"}}]}}\n'
        )
        temporary.replace(storage / "status.json")

    disk_snapshot(285)
    (fixture / "power-check").write_text("")
    alert_id = "7f2c0446057c4433b30c913a860a7295"
    ack = fixture / "ack-alert"
    ack.write_text(f"""#!/bin/sh
[ "$1" = "{alert_id}" ] || exit 1
printf '%s\n' "$1" > '{events / "alert-acknowledged"}'
""")

    master, slave = pty.openpty()
    profile = fixture / "monitor.lua"
    text = (HERE / "a125-monitor.lua").read_text()
    for deployed, replacement in {
        "/dev/ttyS0": os.ttyname(slave),
        "/run/revival-": str(fixture / "revival-"),
        "/run/interface": fixture / "interface",
        "/proc/sys/kernel/random/boot_id": fixture / "boot-id",
        "/proc/uptime": fixture / "uptime",
        "/etc/revival/release": fixture / "release",
        "/bin/busybox ip -4 -o addr show": f"cat '{fixture / 'addresses'}'",
        "/usr/sbin/revival-orderly-power status": f"cat '{fixture / 'power-check'}'",
        "/bin/busybox timeout -k 1 4 /usr/sbin/revivalctl storage acknowledge": f"sh '{ack}'",
    }.items():
        assert deployed in text
        text = text.replace(deployed, str(replacement))
    profile.write_text(text)
    before = termios.tcgetattr(slave)
    cmd = [qemu, "-cpu", "arm926", binary, "--direct", "-c", profile, "lcd-monitor"]

    def read_exact(size):
        received = b""
        while len(received) < size:
            assert select.select([master], [], [], 2)[0], received
            received += os.read(master, size - len(received))
        return received

    def screen(top, bottom):
        draw = b"".join(b"M\x0c" + bytes((index, 16)) + value.encode("ascii").ljust(16)
                        for index, value in enumerate((top, bottom)))
        assert len(draw) == 40
        actual = read_exact(40)
        assert actual == draw, (actual, draw)

    def key(state):
        os.write(master, bytes((0x53, 0x05, 0, state)))

    def publish_text(path, text):
        temporary = path.with_suffix(".synthetic")
        temporary.write_text(text)
        temporary.replace(path)

    def verify_watches(expected):
        proc = Path("/proc") / str(worker.pid)
        watches = []
        for fd in (proc / "fd").iterdir():
            try:
                if os.readlink(fd) == "anon_inode:inotify":
                    watches.append((proc / "fdinfo" / fd.name).read_text().count("inotify wd:"))
            except FileNotFoundError:
                continue
        assert watches == expected, watches

    def uptime(seconds):
        temporary = fixture / "uptime.test"
        temporary.write_text(f"{seconds}.00 290.12\n")
        temporary.replace(fixture / "uptime")

    def backlight(enabled):
        assert read_exact(3) == b"M\x5e" + bytes((enabled,))

    def stage(value):
        # Both production publishers install a complete snapshot via rename.
        temporary = panel / "stage.test"
        temporary.write_text(value + "\n")
        temporary.replace(panel / "stage")

    def timeout(value):
        temporary = panel / "timeout.test"
        temporary.write_text(f"{value}\n")
        temporary.replace(panel / "backlight-timeout")

    def publish(phase, mode="prepare", generation=boot, verified=False):
        report = f"REVIVAL_POWER phase={phase} step=fixture mode={mode} boot={generation}\n"
        if verified:
            (power / "safe-poweroff").write_text(boot + "\n")
            (fixture / "power-check").write_text(report)
        temporary = power / "status.test"
        temporary.write_text(report)
        temporary.replace(power / "status")

    def check_ack(phase):
        for _ in range(30):
            if (panel / "ack").exists():
                assert (panel / "ack").read_text() == f"{boot} {phase}\n"
                return
            time.sleep(0.01)
        raise AssertionError("Missing display acknowledgement")

    try:
        rejected = subprocess.run([*cmd[:-1], "lcd-backlight", "off"], capture_output=True, timeout=3)
        assert rejected.returncode != 0 and not select.select([master], [], [], 0)[0], rejected
        with subprocess.Popen(cmd, cwd=work, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as worker:
            try:
                assert read_exact(2) == b"M\x06"
                key(0)
                backlight(True)
                screen("Avvio Revival", "Attendere...")
                verify_watches([6])
                storage.chmod(0o700)
                stage("ready")
                screen("Dischi standby", "192.168.50.50")
                key(1)
                screen("SoC 40.2 C", "Ventola medium")
                key(1)
                assert not select.select([master], [], [], 0.35)[0], "Held key repeated"
                key(0)
                key(1)
                screen("RAID integro", "Standby 2/2")
                disk_snapshot(285, "unknown", "spinning")
                screen("RAID integro", "Standby 0 ND 1")
                disk_snapshot(285, "unknown", "unknown")
                screen("RAID integro", "Standby ignoto")
                disk_snapshot(285, "standby", "spinning", "warning")
                screen("Allarme SMART", "192.168.50.50")
                disk_snapshot(285, "standby", "spinning", "failed")
                screen("Errore SMART", "192.168.50.50")
                disk_snapshot(285)
                screen("RAID integro", "Standby 2/2")
                key(0)
                key(2)
                screen("SoC 40.2 C", "Ventola medium")
                key(3)
                screen("Dischi standby", "192.168.50.50")
                key(0)
                key(2)
                screen("1.0-stable-lcd", "Su 0g 0h 5m")
                key(3)
                screen("Dischi standby", "192.168.50.50")
                key(0)

                publish_text(thermal / "chassis", "fan=fault power=0 fan_last=fault uptime_s=295\n")
                screen("Errore ventola", "192.168.50.50")
                (thermal / "chassis").unlink()
                screen("Dischi standby", "192.168.50.50")
                publish_text(events / "lcd-alert", "v1 305 warning scsi-timeouts\n")
                uptime(310)
                screen("Timeout SCSI", "192.168.50.50")
                publish_text(thermal / "chassis", "fan=fault power=0 fan_last=fault uptime_s=309\n")
                screen("Errore ventola", "192.168.50.50")
                (thermal / "chassis").unlink()
                screen("Timeout SCSI", "192.168.50.50")
                # Keep the alarm, vary only the IP data sources on the second line.
                lan = fixture / "addresses"
                record = fixture / "interface"
                one = "3: eth1 inet 192.168.50.51/24 scope global\n"
                zero = "2: eth0 inet 192.168.50.50/24 scope global\n"
                lan.write_text(one)
                uptime(314)
                # Synthetic uptime is sampled on the one-second reconciliation.
                assert not select.select([master], [], [], 1.15)[0], "Early cache replacement"
                uptime(315)
                screen("Timeout SCSI", "192.168.50.51")
                lan.write_text("")
                uptime(320)
                screen("Timeout SCSI", "IP non assegnato")
                lan.write_text(zero + "2: eth0 inet 192.168.50.53/24 scope global\n" + one)
                record.write_text("eth0 192.168.50.53 dhcp\n")
                uptime(325)
                screen("Timeout SCSI", "192.168.50.53")
                record.write_text("eth0 192.168.50.50 dhcp\n")
                lan.write_text(zero)
                uptime(330)
                screen("Timeout SCSI", "192.168.50.50")
                uptime(426)
                screen("Dischi standby", "192.168.50.50")
                publish_text(events / "lcd-alert", "v1 900 error ext4-errors\n")
                uptime(427)
                assert not select.select([master], [], [], 1.15)[0], "Future alert accepted"
                publish_text(events / "active-alert", f"v2 90 warning disk-degrading 2 {alert_id}\n")
                assert not select.select([master], [], [], 1.15)[0], "Expired advisory accepted"
                # The producer selects a single RAID-wide v2 alert. Old v1
                # history must not replay it after removal of active-alert.
                active = events / "active-alert"
                publish_text(events / "lcd-alert", "v1 427 error raid-bbl-overlap\n")
                for level, code, label in (
                    ("warning", "raid-bbl-unknown", "Verifica copie"),
                    ("error", "raid-bbl", "Copia a rischio"),
                    ("error", "raid-bbl-overlap", "Rischio 2 copie"),
                ):
                    publish_text(active, f"v2 427 {level} {code} - {alert_id}\n")
                    screen(label, "Due tasti: OK")
                publish_text(thermal / "chassis", "fan=fault power=0 fan_last=fault uptime_s=427\n")
                screen("Errore ventola", "192.168.50.50")
                (thermal / "chassis").unlink()
                screen("Rischio 2 copie", "Due tasti: OK")
                key(3)
                screen("Rischio 2 copie", "Gia visto")
                key(0)
                active.unlink()
                screen("Dischi standby", "192.168.50.50")
                (events / "alert-acknowledged").unlink()
                uptime(431)
                assert not select.select([master], [], [], 1.15)[0], "Stale v1 RAID alert"
                publish_text(events / "active-alert", f"v2 90 error smart-failure 2 {alert_id}\n")
                screen("Errore SMART", "Baia 2 OK: 1+2")
                key(3)
                screen("Errore SMART", "Baia 2 - visto")
                key(0)
                publish_text(events / "active-alert", f"v2 432 error smart-failure 2 {alert_id}\n")
                screen("Dischi standby", "192.168.50.50")
                (events / "active-alert").unlink()
                verify_watches([6])
                stage("stopping")
                screen("Arresto Revival", "Attendere...")
                publish("stopping-services")
                screen("Arresto servizi", "Attendere...")
                check_ack("stopping-services")
                verify_watches([])
                publish("unmounting-volumes")
                screen("Smontaggio dati", "Attendere...")
                check_ack("unmounting-volumes")
                publish("safe-poweroff")
                screen("Errore arresto", "Non spegnere")
                check_ack("error")
                publish("safe-poweroff", verified=True)
                screen("Fine arresto", "Spegnere il NAS")
                check_ack("safe-poweroff")
                key(1)
                key(0)
                key(2)
                key(0)
                verify_watches([])
                stage("ready")
                os.write(master, b"S\x05")  # A truncated press cannot erase the final display.
                assert not select.select([master], [], [], 0.6)[0], "Unsafe redraw"
                check_ack("safe-poweroff")
                publish("rebooting", mode="reboot", verified=True)
                screen("Riavvio", "Attendere...")
                check_ack("rebooting")
                publish("checking", generation="83eabb3c-6784-4e7a-a3f7-8104d34dbc32")
                screen("Dischi standby", "192.168.50.50")

                disk_snapshot(720)
                uptime(730)
                assert not select.select([master], [], [], 0.45)[0], "Blackout before 300 s"
                uptime(731)
                backlight(False)
                (fixture / "addresses").write_text(
                    "2: eth0 inet 192.168.50.50/24 scope global\n3: eth1 inet 192.168.50.51/24 scope global\n"
                )
                (fixture / "interface").write_text("eth1 192.168.50.51 dhcp\n")
                uptime(736)
                assert not select.select([master], [], [], 0.45)[0], "Normal redraw while asleep"
                key(1)
                screen("Dischi standby", "192.168.50.51")
                backlight(True)
                key(1)
                assert not select.select([master], [], [], 0.35)[0], "Wake press changed page"
                key(0)
                key(1)
                screen("SoC sconosciuto", "Ventola n.d.")
                key(0)
                uptime(1036)
                backlight(False)

                publish_text(thermal / "state",
                    "REVIVAL_THERMAL_CHECK pending fan-write=submitted sensor=high mC=80000 "
                    "level=full uptime_s=1036\n"
                )
                screen("Temperatura alta", "192.168.50.51")
                backlight(True)
                uptime(1037)
                publish_text(thermal / "state",
                    "REVIVAL_THERMAL_CHECK pending fan-write=submitted sensor=missing mC=- "
                    "level=full uptime_s=1036\n"
                )
                screen("Sensore termico", "192.168.50.51")
                (thermal / "state").unlink()
                screen("SoC sconosciuto", "Ventola n.d.")
                uptime(1337)
                backlight(False)
                publish("safe-poweroff", verified=True)
                screen("Fine arresto", "Spegnere il NAS")
                backlight(True)
                check_ack("safe-poweroff")
                uptime(1638)
                assert not select.select([master], [], [], 0.45)[0], "Blackout during safe poweroff"
                timeout(0)
                publish("checking", generation="83eabb3c-6784-4e7a-a3f7-8104d34dbc32")
                screen("SoC sconosciuto", "Ventola n.d.")
                uptime(2100)
                assert not select.select([master], [], [], 0.45)[0], "Always-on timeout switched off the panel"
                timeout(30)
                assert not select.select([master], [], [], 0.45)[0], "New timeout did not restart the idle countdown"
                uptime(2129)
                assert not select.select([master], [], [], 0.45)[0], "Blackout before 30 s"
                uptime(2130)
                backlight(False)
                timeout(999)
                backlight(True)
                uptime(2429)
                assert not select.select([master], [], [], 0.45)[0], "Invalid timeout did not fall back to 300 s"
                uptime(2430)
                backlight(False)
                worker.terminate()
                _, stderr = worker.communicate(timeout=3)
                assert worker.returncode == 0, stderr
                assert termios.tcgetattr(slave) == before
            finally:
                if worker.poll() is None:
                    worker.terminate()
                    worker.communicate(timeout=3)
    finally:
        os.close(slave)
        os.close(master)
    print("PASS ARM A125 boot, keys, cached alarms, configurable backlight timeout, wake and safe poweroff")


def verify_guard(work):
    files = {
        "/dev/ttyS0": "/dev/null",
        "/sys/firmware/devicetree/base": work / "tree",
        "runtime=/run": f"runtime={work}",
        "/etc/revival/lcd-hardware": work / "marker",
        "/proc/cmdline": work / "command-line",
        "/sys/class/tty/console/active": work / "active",
        "/etc/inittab": work / "inittab",
        "/proc/tty/driver/serial": work / "serial",
        "/proc/sys/kernel/random/boot_id": work / "boot-id",
        "/usr/sbin/revival-orderly-power": work / "power-status",
        "/usr/libexec/revival/chassis/qcontrol-lcd": work / "render",
        "/usr/libexec/revival/chassis/a125-power.lua": HERE / "a125-power.lua",
        "id -u": "printf 0",
        "ls -ldn --": f"{work}/owners",
    }
    body = (HERE / "lcd-phase").read_text().replace(
        ". /usr/libexec/revival/chassis/lcd-hardware.sh", (HERE / "lcd-hardware.sh").read_text()
    )
    for deployed, fixture in files.items():
        assert deployed in body, deployed
        body = body.replace(deployed, str(fixture))
    script = work / "guard"
    script.write_text(body)
    render = work / "render"
    render.write_text(f'#!/bin/sh\nprintf "%s\\n" "$*" >>"{work / "requests"}"\n')
    render.chmod(0o700)
    owners = work / "owners"
    owners.write_text('#!/bin/sh\nls -ldn -- "$1" | awk \'{$3=0; $4=0; print}\'\n')
    owners.chmod(0o700)
    power_status = work / "power-status"
    parked = work / "parked"
    power_status.write_text(f'#!/bin/sh\n[ "$1" = status ] && [ -f "{parked}" ]\n')
    power_status.chmod(0o700)
    marker = work / "marker"
    (work / "tree/chosen").mkdir(parents=True)
    stdout_path = work / "tree/chosen/stdout-path"
    (work / "tree/compatible").write_bytes(b"qnap,ts419\0marvell,kirkwood\0")
    boot = "b15bbd22-ce5b-466d-b275-2c3cfe176f18"
    (work / "boot-id").write_text(boot + "\n")
    (work / "active").write_text("tty0\n")
    (work / "command-line").write_text("ro rdinit=/init\n")
    (work / "inittab").write_text("::sysinit:/etc/init.d/rcS\n")
    (work / "serial").write_text("0: uart:16550A mmio:0xF1012000 irq:25\n")
    snapshot = work / "revival-orderly-power/status"
    snapshot.parent.mkdir(mode=0o700)
    safe = snapshot.parent / "safe-poweroff"

    def publish(phase, mode, generation=boot):
        snapshot.write_text(f"REVIVAL_POWER phase={phase} step=fixture mode={mode} boot={generation}\n")
        snapshot.chmod(0o600)

    def invoke(phase, status, marker_expected):
        result = subprocess.run(["busybox", "sh", script, phase], capture_output=True, text=True, timeout=5)
        assert result.returncode == status and marker_expected in (result.stdout + result.stderr), result

    publish("safe-poweroff", "prepare")
    invoke("safe-poweroff", 3, "profile-disabled")
    marker.write_text("qu43-v1.3-a125-uart0\n")
    (work / "command-line").write_text("ro console=ttyS0,115200n8\n")
    invoke("safe-poweroff", 3, "uart0-console")
    (work / "command-line").write_text("ro rdinit=/init\n")
    (work / "active").write_text("tty0 ttyS0\n")
    invoke("safe-poweroff", 3, "uart0-console")
    (work / "active").write_text("tty0\n")
    (work / "inittab").write_text("ttyS0::respawn:/sbin/getty -L ttyS0 0 vt100\n")
    invoke("safe-poweroff", 3, "uart0-console")
    (work / "inittab").write_text("::sysinit:/etc/init.d/rcS\n")
    stdout_path.write_bytes(b"serial0:115200n8\0")
    invoke("safe-poweroff", 3, "device-tree-console")
    stdout_path.unlink()
    publish("safe-poweroff", "reboot")
    invoke("safe-poweroff", 3, "wrong-power-mode")
    publish("safe-poweroff", "prepare", "83eabb3c-6784-4e7a-a3f7-8104d34dbc32")
    invoke("safe-poweroff", 3, "stale-or-unmatched-phase")
    publish("volumes-unmounted", "prepare")
    invoke("safe-poweroff", 3, "stale-or-unmatched-phase")
    assert not (work / "requests").exists()
    publish("safe-poweroff", "prepare")
    invoke("safe-poweroff", 3, "storage-not-parked")
    safe.write_text(boot + "\n")
    safe.chmod(0o600)
    invoke("safe-poweroff", 3, "storage-not-parked")
    parked.touch()
    snapshot.chmod(0o644)
    invoke("safe-poweroff", 3, "no-power-phase")
    assert not (work / "requests").exists()
    snapshot.chmod(0o600)
    invoke("safe-poweroff", 0, "banner=submitted")
    publish("rebooting", "reboot")
    invoke("rebooting", 0, "banner=submitted")
    assert [line.rsplit(" ", 1)[1] for line in (work / "requests").read_text().splitlines()] == [
        "safe-poweroff", "rebooting",
    ]
    # An active monitor is the UART owner. Only an exact receipt can
    # satisfy the final phase while it holds the lock.
    acknowledgement = work / "revival-lcd/ack"
    acknowledgement.parent.mkdir(mode=0o700)
    acknowledgement.write_text(f"{boot} safe-poweroff\n")
    acknowledgement.chmod(0o600)
    with (work / "revival-lcd-phase.lock").open("r+") as owner:
        fcntl.flock(owner, fcntl.LOCK_EX)
        invoke("rebooting", 3, "monitor-no-ack")
        acknowledgement.write_text(f"{boot} rebooting\n")
        invoke("rebooting", 0, "banner=submitted")
    assert len((work / "requests").read_text().splitlines()) == 2
    print("PASS disabled, kernel/DT/getty console, current-phase/boot/mode checks, exact receipt and isolated invocation")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    if not __debug__:
        raise RuntimeError("PTY assertions must be enabled")
    parser.add_argument("archive", type=Path, nargs="?")
    parser.add_argument("host", type=Path, nargs="?")
    parser.add_argument("--replay-b2", type=Path, help="verify the pinned offline kit outputs instead of rebuilding")
    parser.add_argument("--qemu", default="qemu-arm")
    parser.add_argument("--output", type=Path, help="save the PTY-tested binary to a new file")
    args = parser.parse_args()
    if args.replay_b2:
        if args.archive or args.host:
            parser.error("--replay-b2 cannot be used with archive or host")
    elif not args.archive or not args.host:
        parser.error("archive and host are required for an independent build")
    with tempfile.TemporaryDirectory(prefix="revival-lcd-") as temporary:
        work = Path(temporary)
        if args.replay_b2:
            binary, monitor = replay_pair(args.replay_b2.resolve())
        else:
            binary, monitor = build(work, args.archive.resolve(), args.host.resolve())
        verify_staging(work, binary, monitor)
        verify_serial(work, binary, args.qemu)
        verify_guard(work)
        verify_monitor(work, monitor, args.qemu)
        if args.output:
            with binary.open("rb") as source, args.output.open("xb") as destination:
                shutil.copyfileobj(source, destination)
            args.output.chmod(0o755)
            print(f"SHA-256 {sha256(args.output.read_bytes()).hexdigest()}  {args.output.name}")
