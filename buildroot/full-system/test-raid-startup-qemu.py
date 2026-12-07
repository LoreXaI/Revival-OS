#!/usr/bin/env python3
"""Test the opt-in RAID startup with disposable ARM disks and a real p2 state volume."""

import argparse
from pathlib import Path
import runpy
import shutil
import struct
import subprocess
import tempfile

import pexpect


HERE = Path(__file__).resolve().parent
shell = runpy.run_path(str(HERE.parent / "phase5/test-services-qemu.py"))["shell"]
MIB = 1024**2
STATE_UUID = "aa345678-1234-1234-1234-123456789012"
DATA_UUID = "bb345678-1234-1234-1234-123456789012"
SERIALS = ("REVIVAL-MEMBER-0", "REVIVAL-MEMBER-1")


def debugfs(image, command, *, write=False):
    flags = ["-w"] if write else []
    return subprocess.run(["debugfs", *flags, "-R", command, image], text=True,
                          check=True, capture_output=True)


def mbr_disk(path, size, partitions):
    with path.open("xb") as disk:
        disk.truncate(size)
        for index, (kind, first, sectors) in enumerate(partitions):
            disk.seek(446 + 16 * index)
            disk.write(struct.pack("<B3xB3xII", 0, kind, first, sectors))
        disk.seek(510)
        disk.write(b"\x55\xaa")


def make_system(images, work):
    original_root = images / "rootfs.ext4"
    root, state, system = (work / name for name in ("root.ext4", "state.ext4", "system.raw"))
    shutil.copyfile(original_root, root)
    inittab = debugfs(root, "cat /etc/inittab").stdout
    remount = "::sysinit:/bin/mount -o remount,rw /\n"
    if inittab.count(remount) != 1:
        raise ValueError("the ARM fixture root mount contract changed")
    updated_init = work / "inittab"
    updated_init.write_text(inittab.replace(remount, ""))
    debugfs(root, "rm /etc/inittab", write=True)
    debugfs(root, f"write {updated_init} /etc/inittab", write=True)

    state_uuid = work / "state-uuid"
    state_uuid.write_text(STATE_UUID + "\n")
    for directory in ("/etc/revival", "/var/lib/revival-state", "/srv", "/srv/revival", "/srv/revival/data"):
        debugfs(root, f"mkdir {directory}", write=True)
    debugfs(root, f"write {state_uuid} /etc/revival/state-uuid", write=True)
    for name in ("revival-state", "revival-raid-read-only", "revival-raid-startup"):
        target = f"/usr/sbin/{name}"
        # The previous fixture may already have the base import helper.
        debugfs(root, f"rm {target}", write=True)
        debugfs(root, f"write {HERE / name} {target}", write=True)
        debugfs(root, f"set_inode_field {target} mode 0100755", write=True)
    for sequence, name in ((35, "revival-state"), (37, "revival-raid-startup")):
        debugfs(root, f"symlink /etc/init.d/S{sequence}{name} /usr/sbin/{name}", write=True)

    with state.open("xb") as fs_image:
        fs_image.truncate(16 * MIB)
    subprocess.run(["mkfs.ext4", "-Fq", "-U", STATE_UUID, "-E", "root_owner=0:0,root_perms=0700", state], check=True)
    root_sectors = root.stat().st_size // 512
    state_sectors = state.stat().st_size // 512
    mbr_disk(system, 2048 * 512 + root.stat().st_size + state.stat().st_size,
             [(0x83, 2048, root_sectors), (0x83, 2048 + root_sectors, state_sectors)])
    with system.open("r+b") as disk:
        disk.seek(2048 * 512)
        for fs_image in (root, state):
            with fs_image.open("rb") as source:
                shutil.copyfileobj(source, disk)
    return system


def test_startup(guest):
    command = "/etc/init.d/S37revival-raid-startup"
    policy = "/var/lib/revival-state/raid-startup"
    owner = "/run/revival-raid-startup.owner"
    absent = f"test ! -e /sys/class/block/md0 && test ! -e {owner}"
    shell(guest, f"/usr/sbin/revival-state require && {absent} && {command} start && {absent}")
    shell(guest, "mdadm --create /dev/md0 --metadata=1.0 --level=1 --raid-devices=2 --assume-clean --run /dev/sdb3 /dev/sdc3")
    shell(guest, f"mkfs.ext4 -q -U {DATA_UUID} /dev/md0 && mount /dev/md0 /srv/revival/data && "
          "printf '%s\\n' startup-fixture >/srv/revival/data/file && umount /srv/revival/data && mdadm --stop /dev/md0")
    shell(guest, "uuid=$(mdadm --examine --export /dev/sdb3 | sed -n 's/^MD_UUID=//p') && test -n \"$uuid\" && "
          "sha256sum /dev/sdb /dev/sdc >/tmp/members.before")
    fields = f'"$uuid" {DATA_UUID} {SERIALS[1]} {SERIALS[0]}'
    shell(guest, f"(umask 077; printf '%s %s %s %s %s\\n' readwrite {fields} >{policy}) && ! {command} start && {absent}")
    shell(guest, f"printf '%s %s %s %s %s\\n' readonly {fields.replace(SERIALS[1], 'WRONG')} >{policy} && "
          f"! {command} start && {absent}")
    shell(guest, f"printf '%s %s %s %s %s\\n' readonly {fields} >{policy} && chmod 0644 {policy} && "
          f"! {command} start && {absent} && chmod 0600 {policy}")
    shell(guest, f"printf '%s %s %s %s %s\\n' readonly {fields.replace(DATA_UUID, STATE_UUID)} >{policy} && "
          f"! {command} start >/tmp/import.failed 2>&1 && grep -q 'filesystem UUID mismatch' /tmp/import.failed && {absent}")
    shell(guest, "umount /var/lib/revival-state && mount -t tmpfs tmpfs /var/lib/revival-state && "
          f"(umask 077; printf '%s %s %s %s %s\\n' readonly {fields} >{policy}) && "
          f"! {command} start && {absent} && umount /var/lib/revival-state && /usr/sbin/revival-state start")
    shell(guest, f"printf '%s %s %s %s %s\\n' readonly {fields} >{policy} && "
          "mount -o remount,ro,nosuid,nodev,noexec,relatime /sys && "
          f"{command} start && {command} status && {command} start && test -s {owner}")
    shell(guest, "grep -q '^/dev/md0 /srv/revival/data ext4 ro,[^ ]*norecovery' /proc/mounts && "
          "grep -qx startup-fixture /srv/revival/data/file && "
          "if (printf x >/srv/revival/data/forbidden) 2>/dev/null; then false; "
          "else test ! -e /srv/revival/data/forbidden; fi")
    shell(guest, f"{command} stop && {command} stop && {absent} && sha256sum -c /tmp/members.before")
    shell(guest, "mount -o remount,bind,rw,nosuid,nodev,noexec,relatime /sys && "
          "awk '$5==\"/sys\" {print $1,$6,$NF}' /proc/self/mountinfo >/tmp/sysfs.before && "
          "grep -Eq ' rw,[^ ]+ ro$' /tmp/sysfs.before && "
          f"{command} start && {command} status && {command} stop && {absent} && "
          "awk '$5==\"/sys\" {print $1,$6,$NF}' /proc/self/mountinfo >/tmp/sysfs.after && "
          "cmp /tmp/sysfs.before /tmp/sysfs.after && sha256sum -c /tmp/members.before")
    shell(guest, f'/usr/sbin/revival-raid-read-only mount "$uuid" /dev/sdb3 {SERIALS[0]} /dev/sdc3 {SERIALS[1]} {DATA_UUID} && '
          f'! {command} start && {command} stop && test ! -e {owner} && grep -qx startup-fixture /srv/revival/data/file && '
          'umount /srv/revival/data && mdadm --stop /dev/md0 && sha256sum -c /tmp/members.before')


def boot(qemu, command, log, check):
    guest = pexpect.spawn(qemu, command, encoding="utf-8", codec_errors="replace", timeout=120)
    guest.logfile_read = log
    try:
        guest.expect("revival-(lab|services) login:")
        guest.sendline("root")
        guest.expect(r"# $", timeout=15)
        check(guest)
        guest.sendline("sync; poweroff")
        guest.expect([r"Power down", "System halted instead", pexpect.EOF], timeout=20)
        if guest.after is pexpect.EOF and "reboot: " not in guest.before:
            raise RuntimeError("guest exited without reaching orderly shutdown")
    finally:
        guest.close(force=True)


def verify_enabled_boot(guest):
    shell(guest, "/usr/sbin/revival-state require && /usr/sbin/revival-raid-startup status && "
          "grep -qx startup-fixture /srv/revival/data/file && "
          "grep -q '^/dev/md0 /srv/revival/data ext4 ro,[^ ]*norecovery' /proc/mounts")
    shell(guest, "/etc/init.d/S37revival-raid-startup stop && test ! -e /sys/class/block/md0 && "
          "test ! -e /run/revival-raid-startup.owner")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("images", type=Path)
    parser.add_argument("--qemu", required=True)
    parser.add_argument("--console", type=Path, required=True)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="revival-raid-startup-") as temp, args.console.open("w") as log:
        work = Path(temp)
        system = make_system(args.images, work)
        command = ["-M", "versatilepb", "-cpu", "arm926", "-m", "256", "-nographic", "-no-reboot",
                   "-kernel", str(args.images / "zImage"), "-dtb", str(args.images / "versatile-pb.dtb"),
                   "-drive", f"file={system},if=scsi,format=raw", "-audio", "none",
                   "-append", "root=/dev/sda1 rootwait ro rootflags=noload console=ttyAMA0,115200",
                   "-netdev", "user,id=lab,restrict=on", "-device", "rtl8139,netdev=lab,romfile=",
                   "-device", "lsi53c895a,id=fixture"]
        for index, serial in enumerate(SERIALS):
            disk = work / f"member-{index}.raw"
            mbr_disk(disk, 64 * MIB, [(0, 0, 0), (0, 0, 0), (0xfd, 2048, 64 * MIB // 512 - 2048)])
            command += ["-drive", f"id=md{index},file={disk},format=raw,if=none", "-device",
                        f"scsi-hd,bus=fixture.0,drive=md{index},serial={serial}"]
        boot(args.qemu, command, log, test_startup)
        boot(args.qemu, command, log, verify_enabled_boot)
    print("PASS p2 policy defaults off, rejects invalid identity and RW, preserves RAID members and stops only owned RO mount")


if __name__ == "__main__":
    main()
