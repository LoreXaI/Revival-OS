#!/usr/bin/env python3
"""Exercise the orderly release of real kernel mounts on ARM926 virtual disks."""

import argparse
from pathlib import Path
import runpy
import shutil
import subprocess
from tempfile import TemporaryDirectory

import pexpect


HERE = Path(__file__).resolve().parent
release = runpy.run_path(str(HERE / "test-release-qemu.py"))
shell = runpy.run_path(str(HERE.parent / "phase5/test-services-qemu.py"))["shell"]


def run_guest(args, work, console):
    image = work / "guest.ext4"
    shutil.copyfile(args.root, image)
    destination = "/usr/sbin/revival-orderly-power"
    controller = "/usr/libexec/revival/power-action"
    files = [(HERE / "revival-orderly-power", destination)]
    if args.power_action:
        files.append((args.power_action, controller))
    for source, target in files:
        for operation in (f"rm {target}", f"write {source} {target}", f"set_inode_field {target} mode 0100755"):
            subprocess.run(["debugfs", "-w", "-R", operation, image], check=True, capture_output=True)
    system = work / "system.raw"
    release["make_disk"](image, args.state, system)
    command = [
        "-M", "versatilepb", "-cpu", "arm926", "-m", "256", "-nographic", "-no-reboot",
        "-audio", "none", "-nic", "none", "-kernel", str(args.kernel), "-dtb", str(args.dtb),
        "-drive", f"file={system},if=scsi,format=raw",
        "-append", "console=ttyAMA0,115200 root=/dev/sda1 rootwait ro rootflags=noload init=/bin/sh panic=-1",
    ]
    for name in ("member-a", "member-b"):
        path = work / f"{name}.raw"
        with path.open("xb") as stream:
            stream.truncate(32 * 1024**2)
        command += ["-drive", f"file={path},if=scsi,format=raw"]
    guest = pexpect.spawn(str(args.qemu), command, encoding="utf-8", codec_errors="replace", timeout=55)
    guest.logfile_read = console
    try:
        guest.expect(r"# $")
        shell(guest, "mount -t proc proc /proc && mount -t sysfs sysfs /sys && "
              "mount -t tmpfs tmpfs /run && /usr/sbin/revival-state start")
        shell(guest, f"! {destination} can-poweroff && ! {destination} poweroff && "
              "test ! -e /run/revival-orderly-power && grep -q ' /var/lib/revival-state ' /proc/self/mountinfo")
        if args.power_action:
            shell(guest, f"{controller} status | grep -q '\"poweroff\":false'")
            shell(guest, "boot=$(cat /proc/sys/kernel/random/boot_id) && { result=0; "
                  f" printf '{{\"boot\":\"%s\",\"confirmation\":\"poweroff\"}}' \"$boot\" | "
                  f"{controller} poweroff >/run/power-response || result=$?; "
                  "test \"$result\" = 4 && grep -q '\"error\":\"unavailable\"' /run/power-response && "
                  "test ! -e /run/revival-power-action/result.log && test ! -e /run/revival-orderly-power; }")
        shell(guest, "mdadm --create /dev/md0 --metadata=1.0 --level=1 --raid-devices=2 --assume-clean "
              "--run /dev/sdb /dev/sdc && mkfs.ext4 -q /dev/md0 && "
              "mount -t ext4 -o errors=remount-ro /dev/md0 /srv/revival/data && "
              "printf 'journal fixture\\n' >/srv/revival/data/probe")
        shell(guest, "sequence=$(cat /sys/class/block/md0/diskseq) && device=$(cat /sys/class/block/md0/dev) && "
              "array=$(mdadm --detail --export /dev/md0 | sed -n 's/^MD_UUID=//p') && "
              'fs=$(blkid /dev/md0 | cut -d \'"\' -f2) && '
              "mount_id=$(awk '$5==\"/srv/revival/data\" {print $1}' /proc/self/mountinfo) && "
              'printf "%s %s %s %s %s\\n" "$sequence" "$device" "$array" "$fs" "$mount_id" '
              ">/run/revival-raid-write.owner")
        shell(guest, "(cd /var/lib/revival-state && exec sleep 60) & blocker=$!")
        shell(guest, f"! {destination} prepare && test ! -e /run/revival-orderly-power/safe-poweroff && "
              f"{destination} status | grep -q 'phase=error step=state' && kill \"$blocker\"")
        shell(guest, f"{destination} prepare && {destination} status | grep -q 'phase=safe-poweroff' && "
              "cmp -s /proc/sys/kernel/random/boot_id /run/revival-orderly-power/safe-poweroff && "
              "! grep -Eq ' /(srv/revival/data|var/lib/revival-state) ' /proc/self/mountinfo && "
              "! grep -Eq '^md[0-9]+ ' /proc/mdstat && grep ' / ext4 ro,[^ ]*norecovery ' /proc/mounts")
    finally:
        guest.close(force=True)
    release["check_root"](image, system)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for path in ("root", "state", "qemu", "kernel", "dtb", "console"):
        parser.add_argument("--" + path, type=lambda value: Path(value).resolve(), required=True)
    parser.add_argument("--power-action", type=lambda value: Path(value).resolve(strict=True),
                        help="also check a compiled ARM API controller on this profile")
    args = parser.parse_args()
    with TemporaryDirectory(prefix="revival-orderly-arm-") as directory, args.console.open("x") as console:
        run_guest(args, Path(directory), console)
    print("PASS ARM926 orderly RAID stop, busy-state refusal, verified state unmount and safe marker")


if __name__ == "__main__":
    main()
