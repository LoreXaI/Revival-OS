#!/usr/bin/env python3
"""Exercise writable RAID transitions on disposable ARM926 disks."""

import argparse
from hashlib import sha256
from pathlib import Path
import runpy
import shutil
import subprocess
import tempfile


HERE = Path(__file__).resolve().parent
FIXTURE = runpy.run_path(str(HERE / "test-raid-startup-qemu.py"))
shell, boot, debugfs = (FIXTURE[name] for name in ("shell", "boot", "debugfs"))
DATA_UUID = FIXTURE["DATA_UUID"]
SERIALS = FIXTURE["SERIALS"]
MIB = FIXTURE["MIB"]
COMMAND = "/usr/sbin/revival-raid-read-write"
THERMAL_MARKER = "/run/fixture-thermal-ready"
POLICY = "/var/lib/revival-state/raid-write"
REPLAY = "/var/lib/revival-state/raid-journal-replay"
REPLAY_PENDING = "/var/lib/revival-state/raid-journal-replay-pending"
MOUNT_RO = "grep -q '^/dev/md0 /srv/revival/data ext4 ro,[^ ]*norecovery' /proc/mounts"
MOUNT_ABSENT = "! grep -q ' /srv/revival/data ' /proc/mounts"
MANAGED = "/usr/libexec/revival/storage-layout-managed"
HOLD = "/var/lib/revival-state/storage-layout-hold"
PENDING = "/var/lib/revival-state/storage-layout-integrity-pending"
SERVICE_FIXTURE = """#!/bin/sh
set -eu
case "${0##*/}" in
    revival-smb-*)
        name=smb
        volatile=/run/fixture-smb-active
        case "$1" in config-active) test -f "$volatile" || exit 3; echo read-write; exit ;; esac
        ;;
    revival-amule)
        name=amule
        volatile=/run/fixture-amule-active
        case "$1" in config-active) test -f "$volatile" || exit 3; echo running; exit ;; esac
        ;;
    revival-media)
        name=media
        volatile=/run/fixture-media-active
        case "$1" in
            config-active) if [ -f "$volatile" ]; then echo running; fi; exit ;;
            volume-root) echo /different-volume; exit ;;
        esac
        ;;
esac
printf '%s %s\n' "$name" "$1" >>/run/fixture-storage-services
case "$1" in start) touch "$volatile" ;; stop|shutdown) rm -f "$volatile" ;; esac
"""


def stage_system(images, work):
    system = FIXTURE["make_system"](images, work)
    root = work / "root.ext4"
    thermal = work / "fixture-thermal"
    thermal.write_text(f'#!/bin/sh\ntest "$#:$1" = 1:ready && test -f {THERMAL_MARKER}\n')
    service = work / "fixture-service"
    service.write_text(SERVICE_FIXTURE)
    for path in ("/usr/libexec", "/usr/libexec/revival"):
        debugfs(root, f"mkdir {path}", write=True)
    for source, path in ((HERE / "revival-raid-read-write", COMMAND),
                         (HERE / "S38revival-raid-read-write", "/etc/init.d/S38revival-raid-read-write"),
                         (HERE / "storage-layout/storage-layout-managed", MANAGED),
                         (thermal, "/usr/sbin/revival-thermal"),
                         (service, "/usr/sbin/revival-smb-read-only"), (service, "/usr/sbin/revival-smb-read-write"),
                         (service, "/usr/sbin/revival-amule"), (service, "/usr/sbin/revival-media")):
        debugfs(root, f"write {source} {path}", write=True)
        debugfs(root, f"set_inode_field {path} mode 0100755", write=True)
    with system.open("r+b") as disk, root.open("rb") as filesystem:
        disk.seek(MIB)
        shutil.copyfileobj(filesystem, disk)
    return system


def make_pending_journal(work):
    image, before, after = (work / name for name in ("journal.ext4", "before", "after"))
    with image.open("xb") as output:
        output.truncate(32 * MIB)
    subprocess.run(["mkfs.ext4", "-q", "-F", "-b", "4096", "-U", DATA_UUID, image], check=True)
    before.write_bytes(b"a" * 4096)
    after.write_bytes(b"b" * 4096)
    debugfs(image, f"write {before} /journal-check", write=True)
    block = debugfs(image, "blocks /journal-check").stdout.strip()
    assert block.isdecimal(), block
    commands = f"journal_open\njournal_write -b {block} {after}\njournal_close\n"
    subprocess.run(["debugfs", "-w", image], input=commands, text=True, check=True, capture_output=True)
    header = subprocess.check_output(["dumpe2fs", "-h", image], text=True, stderr=subprocess.DEVNULL)
    assert "needs_recovery" in header and "Filesystem state:         clean" in header, header
    return image, sha256(before.read_bytes()).hexdigest(), sha256(after.read_bytes()).hexdigest()


def check(guest):
    startup = "/etc/init.d/S37revival-raid-startup"
    shell(guest, "/usr/sbin/revival-state require && test -x /sbin/dumpe2fs && test -x /sbin/tune2fs && "
          "/etc/init.d/S38revival-raid-read-write start && test ! -e /sys/class/block/md0")
    shell(guest, "mdadm --create /dev/md0 --metadata=1.0 --level=1 --raid-devices=2 --bitmap=none "
          "--assume-clean --run /dev/sdb3 /dev/sdc3")
    shell(guest, f"mkfs.ext4 -q -U {DATA_UUID} /dev/md0 && tune2fs -e remount-ro /dev/md0 && mount /dev/md0 /srv/revival/data && "
          "printf '%s\\n' pristine >/srv/revival/data/file && umount /srv/revival/data && mdadm --stop /dev/md0")
    shell(guest, "uuid=$(mdadm --examine --export /dev/sdb3 | sed -n 's/^MD_UUID=//p') && test -n \"$uuid\"")
    fields = f'"$uuid" {DATA_UUID} {SERIALS[0]} {SERIALS[1]}'
    shell(guest, f"(umask 077; printf '%s %s %s %s %s\\n' readonly {fields} >/var/lib/revival-state/raid-startup) && "
          f"{startup} start && {MOUNT_RO} && ! {COMMAND} enable && ! {COMMAND} status")
    shell(guest, "cat /run/revival-raid-startup.owner && blkid /dev/md0 && "
          "for field in level metadata_version raid_disks degraded sync_action resync_start reshape_position; do "
          "printf '%s ' \"$field\"; cat /sys/class/block/md0/md/\"$field\"; done")
    shell(guest, f"(umask 077; printf '%s %s %s %s %s\\n' readwrite {fields} >{POLICY}) && "
          f"! {COMMAND} enable 2>/tmp/rw.error && cat /tmp/rw.error && grep -q 'fresh thermal readiness required' /tmp/rw.error && {MOUNT_RO}")
    shell(guest, f"touch {THERMAL_MARKER} && printf '%s %s %s %s %s\\n' readwrite "
          f"{fields.replace(SERIALS[0], 'WRONG')} >{POLICY} && ! {COMMAND} enable 2>/tmp/rw.error && "
          f"grep -q 'member role, serial or clean metadata mismatch' /tmp/rw.error && {MOUNT_RO}")
    shell(guest, f"printf '%s %s %s %s %s\\n' readwrite {fields} >{POLICY} && "
          "mkdir -p -m 0700 /run/revival-smb && "
          f"(exec 6>/run/revival-smb/lock; flock -n 6 && ! {COMMAND} enable 2>/tmp/rw.error) && "
          f"grep -q 'a data service is changing state' /tmp/rw.error && {MOUNT_RO}")
    shell(guest, "printf '0\\n' >/tmp/pending-resync && "
          "mount --bind /tmp/pending-resync /sys/class/block/md0/md/resync_start && "
          f"! {COMMAND} enable 2>/tmp/rw.error && grep -q 'complete owned read-only array' /tmp/rw.error && {MOUNT_RO} && "
          "umount /sys/class/block/md0/md/resync_start")

    shell(guest, f"mount -o remount,ro,nosuid,nodev,noexec,relatime /sys && {COMMAND} enable && {COMMAND} status")
    shell(guest, "mkdir /tmp/consumer-view && mount --bind /srv/revival/data /tmp/consumer-view && "
          f"{COMMAND} status && ! {COMMAND} disable && umount /tmp/consumer-view")
    shell(guest, "printf '%s\\n' authorized-write >/srv/revival/data/write-fixture && "
          "grep -qx authorized-write /srv/revival/data/write-fixture && "
          f"unlink {THERMAL_MARKER} && ! {COMMAND} status && ! {startup} stop")
    shell(guest, f"/etc/init.d/S38revival-raid-read-write stop && {MOUNT_RO} && "
          f"grep -qx authorized-write /srv/revival/data/write-fixture && ! {COMMAND} status && {startup} status")
    shell(guest, f"{startup} stop && {MOUNT_ABSENT} && test ! -e /run/revival-raid-write.owner")
    print("PASS explicit policy, exact arrays/serials, thermal gate, consumer lock, no-resync check, RW CRUD and owned RO return")

    shell(guest, "mount -o remount,rw,nosuid,nodev,noexec,relatime /sys && "
          "mdadm --assemble --run /dev/md0 /dev/sdb3 /dev/sdc3 && tune2fs -E force_fsck /dev/md0 && mdadm --stop /dev/md0")
    shell(guest, f"touch {THERMAL_MARKER} && {startup} start && {MOUNT_RO} && "
          "sha256sum /dev/sdb /dev/sdc >/tmp/members.dirty")
    shell(guest, f"! {COMMAND} enable 2>/tmp/rw.error && grep -q 'unclean or requires journal replay' /tmp/rw.error && "
          f"{MOUNT_RO} && {startup} status && {startup} stop && {MOUNT_ABSENT} && sha256sum -c /tmp/members.dirty")
    print("PASS dirty ext4 rejected before promotion, returned to owned RO without changing either member")


def check_journal(guest, before, after):
    startup = "/etc/init.d/S37revival-raid-startup"
    shell(guest, "mdadm --assemble --run /dev/md0 /dev/sdb3 /dev/sdc3 && "
          "dd if=/dev/sdd of=/dev/md0 bs=1M count=32 conv=fsync && mdadm --stop /dev/md0")
    shell(guest, f"{startup} start && {MOUNT_RO} && sha256sum /srv/revival/data/journal-check | grep -q '^{before} '")
    shell(guest, f"! {COMMAND} enable 2>/tmp/rw.error && grep -q 'requires journal replay' /tmp/rw.error && "
          f"{MOUNT_RO} && test ! -e {REPLAY_PENDING}")
    shell(guest, f"(umask 077; printf 'journal-only\\n' >{REPLAY}) && "
          "printf '#!/bin/sh\\nexit 8\\n' >/tmp/fixture-e2fsck && chmod 0700 /tmp/fixture-e2fsck && "
          "mount --bind /tmp/fixture-e2fsck /sbin/e2fsck")
    shell(guest, f"! {COMMAND} enable 2>/tmp/rw.error && grep -q 'journal-only replay did not leave' /tmp/rw.error && "
          f"{MOUNT_RO} && test -s {REPLAY_PENDING} && umount /sbin/e2fsck")
    shell(guest, f"! {COMMAND} enable 2>/tmp/rw.error && grep -q 'previous journal replay remains unresolved' /tmp/rw.error && "
          f"{MOUNT_RO} && test -s {REPLAY_PENDING} && unlink {REPLAY_PENDING}")
    shell(guest, f"{COMMAND} enable && {COMMAND} status && test ! -e {REPLAY_PENDING} && "
          f"sha256sum /srv/revival/data/journal-check | grep -q '^{after} '")
    shell(guest, f"{COMMAND} disable && {startup} stop && {MOUNT_ABSENT}")
    print("PASS opt-in replay of a committed transaction, failed replay recovery and retry guard on copied RAID")


def leave_managed_offline(guest):
    startup = "/usr/sbin/revival-raid-startup"
    shell(guest, f"{startup} start && {COMMAND} enable && {COMMAND} status && "
          "printf '%s\\n' before-layout >/srv/revival/data/managed-check && "
          "mkdir -p /tmp/layout-view /run/revival-media && mount --bind /srv/revival/data /tmp/layout-view && "
          "touch /run/fixture-smb-active /run/fixture-media-active && "
          "(umask 077; printf '%s\\n' '99 7:99' >/run/revival-media/volume-id)")
    shell(guest, f"! {MANAGED} unmount && test ! -e {HOLD} && test ! -e /run/fixture-storage-services && "
          "grep -qx before-layout /tmp/layout-view/managed-check && umount /tmp/layout-view")
    shell(guest, "(cd /srv/revival/data && exec sleep 120) & fixture_pid=$!; "
          f"sleep 1 && ! {MANAGED} unmount && test -s {HOLD} && ! [ -e /run/fixture-smb-active ] && "
          f"{MANAGED} recover && test ! -e {HOLD} && test -e /run/fixture-smb-active && "
          "test -e /run/fixture-media-active && grep -qx 'smb stop' /run/fixture-storage-services && "
          "grep -qx 'smb start' /run/fixture-storage-services && test \"$(wc -l </run/fixture-storage-services)\" = 2 && "
          "kill \"$fixture_pid\" && { wait \"$fixture_pid\" 2>/dev/null || true; }")
    shell(guest, f"{MANAGED} unmount && {MOUNT_ABSENT} && test ! -e /sys/class/block/md0 && "
          f"{startup} start && {MOUNT_ABSENT} && test -s {HOLD}")
    shell(guest, f"(umask 077; printf '{{}}\\n' >{PENDING}) && ! {MANAGED} mount && {MOUNT_ABSENT} && rm {PENDING}")


def recover_managed_after_boot(guest):
    startup = "/usr/sbin/revival-raid-startup"
    shell(guest, f"test -s {HOLD} && {MOUNT_ABSENT} && test ! -e /sys/class/block/md0 && touch {THERMAL_MARKER} && "
          f"{MANAGED} mount && {COMMAND} status && grep -qx before-layout /srv/revival/data/managed-check && test ! -e {HOLD} && "
          "test -f /run/fixture-smb-active && test \"$(cat /run/fixture-storage-services)\" = 'smb start'")
    replacement_uuid = "cc345678-1234-1234-1234-123456789012"
    shell(guest, f"{MANAGED} unmount && {MOUNT_ABSENT} && "
          "mdadm --assemble --run /dev/md0 /dev/sdb3 /dev/sdc3 && "
          f"mkfs.ext4 -Fq -U {replacement_uuid} /dev/md0 && mdadm --stop /dev/md0")
    shell(guest, f"read -r _ array old_fs first second </var/lib/revival-state/raid-startup && "
          "(umask 077; printf '%s %s downloads\\n' \"$array\" \"$old_fs\" >/var/lib/revival-state/rtorrent-raid) && "
          f"(umask 077; printf '{{}}\\n' >{PENDING}) && "
          f'{MANAGED} adopt "$array" "$old_fs" "$array" {replacement_uuid} && '
          f"grep -q {replacement_uuid} /var/lib/revival-state/rtorrent-raid && "
          f"! {MANAGED} mount && {MOUNT_ABSENT} && rm {PENDING}")
    shell(guest, f"{MANAGED} mount && {COMMAND} status && test ! -e /srv/revival/data/managed-check && "
          f"test -d /srv/revival/data/lost+found && {COMMAND} disable && {startup} stop && {MOUNT_ABSENT}")
    print("PASS managed volume alias rejection, busy recovery, selective service resume, offline reboot and verified UUID adoption")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("images", type=Path)
    parser.add_argument("--qemu", required=True)
    parser.add_argument("--console", type=Path, required=True)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="revival-raid-rw-") as temp, args.console.open("w") as log:
        work = Path(temp)
        system = stage_system(args.images, work)
        journal, before, after = make_pending_journal(work)
        command = ["-M", "versatilepb", "-cpu", "arm926", "-m", "256", "-nographic", "-no-reboot",
                   "-kernel", str(args.images / "zImage"), "-dtb", str(args.images / "versatile-pb.dtb"),
                   "-drive", f"file={system},if=scsi,format=raw", "-audio", "none",
                   "-append", "root=/dev/sda1 rootwait ro rootflags=noload console=ttyAMA0,115200",
                   "-netdev", "user,id=lab,restrict=on", "-device", "rtl8139,netdev=lab,romfile=",
                   "-device", "lsi53c895a,id=fixture"]
        for index, serial in enumerate(SERIALS):
            disk = work / f"member-{index}.raw"
            FIXTURE["mbr_disk"](disk, 64 * MIB, [(0, 0, 0), (0, 0, 0), (0xfd, 2048, 64 * MIB // 512 - 2048)])
            command += ["-drive", f"id=md{index},file={disk},format=raw,if=none", "-device",
                        f"scsi-hd,bus=fixture.0,drive=md{index},serial={serial}"]
        command += ["-drive", f"id=journal,file={journal},format=raw,if=none,readonly=on", "-device",
                    "scsi-hd,bus=fixture.0,drive=journal,serial=REVIVAL-TEST-JOURNAL"]

        def verify(guest):
            check(guest)
            check_journal(guest, before, after)
            leave_managed_offline(guest)

        boot(args.qemu, command, log, verify)
        boot(args.qemu, command, log, recover_managed_after_boot)


if __name__ == "__main__":
    main()
