#!/usr/bin/env python3
"""Cut power on disposable ARM926 arrays, then exercise the installed boot path."""
import argparse
import json
from pathlib import Path
import runpy
import shutil
import signal
import subprocess
import tempfile

import pexpect

HERE = Path(__file__).resolve().parent
LAB = runpy.run_path(str(HERE / "test-raid-assemble-qemu.py"))
FIXTURE = LAB["FIXTURE"]
VOLUMES = LAB["WRITER"]["VOLUMES"]
shell = FIXTURE["shell"]
MIB = FIXTURE["MIB"]
FS = FIXTURE["DATA_UUID"]
SERIALS = FIXTURE["SERIALS"]
STATE = "/var/lib/revival-state"
VOLUME = "/usr/libexec/revival/storage-volumes"
PROFILES = ["primary", "raid1-2", *LAB["WRITER"]["PROFILES"]]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("images", type=Path)
    parser.add_argument("--qemu", required=True)
    parser.add_argument("--bitmap", action="store_true", help="use a native internal bitmap")
    variants = parser.add_mutually_exclusive_group()
    variants.add_argument("--thermal-delay", action="store_true", help="delay platform readiness before discovery")
    variants.add_argument("--interrupt", action="store_true", help="exercise the primary upgrade and a second cut")
    parser.add_argument("--profile", required=True, choices=PROFILES)
    for option in ("console", "layout-helper", "libcrypto", "busybox", "module-tree", "protection-helper"):
        parser.add_argument("--" + option, type=Path, required=True)
    args = parser.parse_args()
    primary = args.profile == "primary"
    if args.interrupt and not primary:
        parser.error("--interrupt requires --profile primary")
    level, count = ("raid1-2" if primary else args.profile).split("-")
    if args.bitmap and level == "raid0":
        parser.error("--bitmap requires a redundant level")
    members = " ".join("/dev/sd" + letter + ("3" if primary else "1") for letter in "bcde"[:int(count)])
    device = "/dev/md0" if primary else "/dev/md1"
    md = "/sys/block/" + device.split("/")[-1] + "/md"
    target = "/srv/revival/data" if primary else "/srv/revival/volumes/$id"

    with tempfile.TemporaryDirectory(prefix="revival-boot-") as directory, args.console.open("w") as log:
        work = Path(directory)
        system = VOLUMES["stage_system"](args.images, work, args.layout_helper, args.libcrypto)
        root = work / "root.ext4"

        def install(source, path):
            debugfs = FIXTURE["debugfs"]
            debugfs(root, f"rm {path}", write=True)
            debugfs(root, f"write {source.resolve()} {path}", write=True)
            debugfs(root, f"set_inode_field {path} mode 0100755", write=True)

        install(args.busybox, "/bin/busybox")
        install(args.protection_helper, "/usr/libexec/revival/storage-protection")
        for name in ("revival-supervise", "revival-raid-read-write", "S38revival-raid-read-write", "S52revival-smb"):
            install(HERE.parent / name, ("/etc/init.d/" if name.startswith("S") else "/usr/sbin/") + name)
        install(HERE / "storage-raid-boot", "/usr/libexec/revival/storage-raid-boot")
        FIXTURE["debugfs"](root, "mkdir /usr/lib/revival", write=True)
        install(HERE.parent / "service-recovery.sh", "/usr/lib/revival/service-recovery.sh")
        thermal = work / "thermal"
        thermal.write_text('#!/bin/sh\ntest "$1" = ready && test ! -f /run/hot\n')
        install(thermal, "/usr/sbin/revival-thermal")
        service = work / "service"
        service.write_text('#!/bin/sh\necho "${0##*/} $1" >>/run/calls\n'
                           'if [ -e /run/fail-first ]; then rm /run/fail-first; exit 1; fi\n')
        for mode in ("read-write", "read-only"):
            install(service, "/usr/sbin/revival-smb-" + mode)
        init = work / "init"
        init.write_text('#!/bin/sh\n[ "$1" = start ] || exit 0\ndmesg -n 1\necho eth0 >/run/interface\n')
        for module in LAB["NATIVE"]["modules_for"](level):
            destination = "/usr/lib/" + Path(module).name
            install(args.module_tree / module, destination)
            with init.open("a") as script:
                script.write("insmod " + destination + "\n")
        if args.thermal_delay:
            FIXTURE["debugfs"](root, "symlink /usr/bin/timeout /bin/busybox", write=True)
            # Versatile PB has neither Kirkwood modules nor a thermal platform DT.
            for source, path in [(HERE.parent / "revival-raid-startup", "/usr/sbin/revival-raid-startup"),
                                 (HERE / "storage-volumes", VOLUME)]:
                staged = work / source.name
                staged.write_text(source.read_text().replace("/sys/firmware/devicetree/base/compatible",
                                                             "/run/fixture-compatible")
                                  .replace("timeout -k 1 8 modprobe pci_mvebu", "true")
                                  .replace("timeout -k 1 8 modprobe sata_mv", "true"))
                install(staged, path)
            policies = (f"{STATE}/raid-startup {STATE}/raid-write {STATE}/raid-write-autostart"
                        if primary else f"{STATE}/storage-volumes/*")
            registered = STATE + ("/raid-startup" if primary else "/fixture-id")
            counters = "awk '{print $1,$3,$5,$7}' /sys/block/sd[b-e]/stat"
            with init.open("a") as script:
                script.write(f"if test -f {registered}; then\n"
                             "echo qnap,ts419 >/run/fixture-compatible\ntouch /run/hot\n"
                             f"sha256sum {policies} >/run/config-before\n{counters} >/run/io-before\nfi\n")
        install(init, "/etc/init.d/S36fixture")
        with system.open("r+b") as disk, root.open("rb") as filesystem:
            disk.seek(MIB)
            shutil.copyfileobj(filesystem, disk)
        command = [
            "-M", "versatilepb", "-cpu", "arm926", "-m", "256", "-nographic", "-no-reboot",
            "-kernel", str(args.images / "zImage"), "-dtb", str(args.images / "versatile-pb.dtb"),
            "-drive", f"file={system},if=scsi,format=raw", "-audio", "none",
            "-append", "root=/dev/sda1 rootwait ro rootflags=noload console=ttyAMA0,115200",
            "-netdev", "user,id=lab,restrict=on", "-device", "rtl8139,netdev=lab,romfile=",
            "-device", "lsi53c895a,id=fixture",
        ]
        for index in range(int(count)):
            disk = work / f"member-{index}.raw"
            if primary:
                serial = SERIALS[index]
                FIXTURE["mbr_disk"](disk, 64 * MIB, [(0, 0, 0), (0, 0, 0), (0xfd, 2048, 63 * 2048)])
            else:
                serial = f"REVIVAL-BOOT-{index}"
                with disk.open("xb") as stream:
                    stream.truncate(64 * MIB)
                uuid = VOLUMES["MEMBERS"][index]
                subprocess.run(["sgdisk", "-n", "1:2048:0", "-t", "1:fd00", "-u", f"1:{uuid}", disk],
                               check=True, stdout=subprocess.DEVNULL)
            command += ["-drive", f"id=md{index},file={disk},format=raw,if=none",
                        "-device", f"scsi-hd,bus=fixture.0,drive=md{index},serial={serial}"]

        guest = pexpect.spawn(args.qemu, command, encoding="utf-8", codec_errors="replace", timeout=120)
        guest.logfile_read = log
        try:
            guest.expect("revival-(lab|services) login:")
            guest.sendline("root")
            guest.expect(r"# $", timeout=15)
            metadata = "1.0" if primary else "1.2"
            bitmap = "--bitmap=internal " if args.bitmap else ""
            shell(guest, f"mdadm --create {device} --metadata={metadata} --level={level} --raid-devices={count} "
                  f"{bitmap}--run {members}")
            if level != "raid0":
                shell(guest, f'(mdadm --wait {device} || test "$(cat {md}/sync_action)" = idle) && '
                      f'echo 3600 >{md}/safe_mode_delay')
            shell(guest, f'mkfs.ext4 -Fq -U {FS} {device} && '
                  f'uuid=$(mdadm --detail --export {device} | sed -n "s/^MD_UUID=//p") && test -n "$uuid"')
            if primary:
                fields = f'"$uuid" {FS} {SERIALS[0]} {SERIALS[1]}'
                shell(guest, f'umask 077; echo readonly {fields} >{STATE}/raid-startup && '
                      f'echo readwrite {fields} >{STATE}/raid-write && echo enable >{STATE}/raid-write-autostart && '
                      f'mkdir {STATE}/samba && touch {STATE}/samba/write-enabled && mount {device} {target}')
                if args.interrupt:
                    shell(guest, f'echo "$(cat /proc/sys/kernel/random/boot_id) $uuid {FS}" '
                          f'>{STATE}/raid-journal-replay-pending && sync')
            else:
                parts = " ".join(VOLUMES["MEMBERS"][:int(count)])
                shell(guest, f'id=$({VOLUME} register Archive {level} "$uuid" {FS} {parts}) && '
                      f'{VOLUME} mount "$id" && echo "$id" >{STATE}/fixture-id')
            shell(guest, f'echo survivor >{target}/marker && sync && mdadm --examine {members.split()[0]} && '
                  f'cat {md}/layout {md}/component_size && dumpe2fs -h {device} | grep -w needs_recovery')
            if args.bitmap:
                shell(guest, f'test "$(cat {md}/consistency_policy)" = bitmap')
            if level != "raid0":
                for node in members.split():
                    shell(guest, f"mdadm --examine {node} | grep -E 'State *: active$'")
        finally:
            guest.kill(signal.SIGKILL)
            guest.close(force=True)

        def setup_gate(guest):
            shell(guest, "mkdir -p /run/revival-storage-health /run/revival-supervision && "
                  "chmod 755 /run/revival-supervision && echo mode=normal >/run/revival-supervision/snapshot && "
                  "read now _ </proc/uptime && now=${now%%.*} && "
                  "{ echo $now; for i in /sys/block/sd[b-e]; do "
                  "echo $(cat $i/diskseq) ${i##*/} spinning $now 27 passed good - -; done; } "
                  ">/run/revival-storage-health/protection-input && "
                  "/usr/libexec/revival/storage-protection evaluate --fixture / && "
                  "cat /run/revival-storage-protection/*gate")

        def setup(guest):
            if args.thermal_delay:
                shell(guest, f"test ! -e {md} && grep -Fx 'missing thermal' /run/revival-boot-*.status && "
                      f"/usr/sbin/revival-supervise check && test ! -e {md} && "
                      f"{counters} | cmp -s - /run/io-before && sha256sum -c /run/config-before")
                shell(guest, "/usr/libexec/revival/storage-layout status >/run/status && "
                      "grep -q '\"phase\":\"protections\"' /run/status")
                shell(guest, "rm /run/hot && /usr/sbin/revival-supervise check && sha256sum -c /run/config-before")
                record = f"{STATE}/raid-startup" if primary else f"{STATE}/storage-volumes/*"
                shell(guest, f"uuid=$(awk '{{print ${2 if primary else 3}}}' {record}) && "
                      f'mdadm --detail --export {device} | grep -Fx "MD_UUID=$uuid"')
            shell(guest, f'mdadm --examine {members.split()[0]} && cat /proc/mdstat && ls /run')
            if not primary:
                shell(guest, f'id=$(cat {STATE}/fixture-id)')
            setup_gate(guest)
            phase = "protections" if args.thermal_delay else "waiting"
            shell(guest, f'test "$(cat {md}/array_state)" = readonly && grep -Fx {phase} /run/revival-boot-*.status')

        def interrupt(guest):
            setup(guest)
            startup = "/usr/sbin/revival-raid-startup"
            supervise = "/usr/sbin/revival-supervise"
            status = "/run/revival-boot-primary.status"
            owner = "/run/revival-boot-primary.owner"
            readonly = f'test "$(cat {md}/array_state)" = readonly'
            auth = STATE + "/raid-write-autostart"
            shell(guest, f'touch /run/hot && {supervise} check && grep -Fx protections {status} && '
                  f'{readonly} && rm /run/hot && {supervise} maintenance && {supervise} check && {readonly}')
            shell(guest, f'cp -p {owner} /run/saved && sed -i "1s/^[0-9]*/9000/" {owner} && '
                  f'{supervise} resume && {supervise} check && grep -Fx topology {status} && '
                  f'{readonly} && mv /run/saved {owner}')
            shell(guest, f'touch {STATE}/storage-layout-hold && {startup} stop && '
                  f'test ! -e {md} && rm {STATE}/storage-layout-hold && mv {auth} {auth}.bak && '
                  'sha256sum /dev/sdb3 /dev/sdc3 >/run/clean.digest')
            shell(guest, f'{startup} start && {supervise} check && grep -Fx readonly {status} && '
                  f'{readonly} && {startup} stop && sha256sum -c /run/clean.digest && mv {auth}.bak {auth}')
            shell(guest, f'echo 1 >/sys/block/sdc/device/delete && ! {startup} start && '
                  f'grep "^missing " {status} && {supervise} check && test ! -e {md}')
            shell(guest, 'echo "0 1 0" >/sys/class/scsi_host/host1/scan && sleep 1 && test -b /dev/sdc3')
            shell(guest, f'{supervise} check && {readonly} && grep -Fx protections {status}')
            shell(guest, f'echo 64 >{md}/sync_speed_max && echo 1 >{md}/sync_speed_min')
            setup_gate(guest)
            shell(guest, f'{supervise} check && grep "^resync" {status} && '
                  f'test "$(cat {md}/sync_action)" = resync && cat /proc/mdstat')

            def sample():
                output = shell(guest, "/usr/libexec/revival/storage-layout status")
                payload = json.loads(next(line for line in output.splitlines() if line.startswith("{")))
                cold = next(row for row in payload["boot_recovery"] if row["volume"] == "primary")
                array = next(row for row in payload["arrays"] if row["device"] == device)
                assert cold["array_uuid"] == array["uuid"] and cold["phase"] == "resync", payload
                assert array["sync_action"] == "resync" and "sync_progress" in array, array
                return cold, array["sync_progress"]

            for _ in range(5):
                shell(guest, "sleep 1")
                cold, live = sample()
                if cold["eta_seconds"] is not None:
                    break
            assert cold["md_confirmed"] is True and 0 <= cold["percent"] < 100 and cold["eta_seconds"] > 0, cold
            assert live == {key: cold[key] for key in ("percent", "eta_seconds")}, (cold, live)
            for stale in ("resync generation 9000", "resync 99"):
                shell(guest, f'echo "{stale}" >{status}')
                cold, live = sample()
                assert cold["md_confirmed"] is False and cold["percent"] is None and cold["eta_seconds"] is None, cold
                assert live["percent"] is not None, live

        if args.interrupt:
            guest = pexpect.spawn(args.qemu, command, encoding="utf-8", codec_errors="replace", timeout=120)
            guest.logfile_read = log
            try:
                guest.expect("revival-(lab|services) login:")
                guest.sendline("root")
                guest.expect(r"# $", timeout=15)
                interrupt(guest)
            finally:
                guest.kill(signal.SIGKILL)
                guest.close(force=True)

        def verify(guest):
            setup(guest)
            if primary:
                shell(guest, "touch /run/fail-first && test ! -e /run/calls")
            for _ in range(6):
                output = shell(guest, "sleep 1; /usr/sbin/revival-supervise check && cat /proc/mdstat && "
                               "cat /run/revival-boot-*.status")
                if "complete" in output:
                    break
            shell(guest, f'grep -Fx complete /run/revival-boot-*.status && grep -Fx survivor {target}/marker && '
                  f'test ! -e /run/revival-boot-*.owner && ! ls {STATE}/raid-journal-replay-pending*')
            if primary:
                shell(guest, "test $(wc -l </run/calls) = 2 && "
                      "test $(grep -Fxc 'revival-smb-read-write start' /run/calls) = 2")
            shell(guest, "/usr/libexec/revival/storage-layout status >/run/status && "
                  "grep -q '\"phase\":\"complete\"' /run/status")

            if args.thermal_delay:
                shell(guest, "sha256sum -c /run/config-before")

            # Exercise the ordinary clean path with the new helper installed.
            if primary:
                shell(guest, "/etc/init.d/S38revival-raid-read-write stop && /usr/sbin/revival-raid-startup stop")
                shell(guest, "/usr/sbin/revival-raid-startup start && /etc/init.d/S38revival-raid-read-write start")
            else:
                shell(guest, f"{VOLUME} shutdown")
                shell(guest, f"{VOLUME} boot")
            shell(guest, f'test ! -e /run/revival-boot-*.owner && grep -Fx survivor {target}/marker')

        FIXTURE["boot"](args.qemu, command, log, verify)
        print(f"PASS cold recovery and clean remount {args.profile}")


if __name__ == "__main__":
    main()
