#!/usr/bin/env python3
"""Rejoin a returning original member in an isolated ARM926 guest."""
import argparse
from pathlib import Path
import runpy
import shutil
import tempfile


HERE = Path(__file__).resolve().parent
FIXTURE = runpy.run_path(str(HERE.parent / "test-raid-startup-qemu.py"))
NATIVE = runpy.run_path(str(HERE / "test-native-raid-modes-qemu.py"))
WRITER = runpy.run_path(str(HERE / "test-storage-volume-writer-qemu.py"))
MIB = FIXTURE["MIB"]
SERIALS = FIXTURE["SERIALS"]
DATA_UUID = FIXTURE["DATA_UUID"]
shell = FIXTURE["shell"]


def verify(guest):
    helper = "/usr/libexec/revival/storage-raid-rejoin"
    payload = "/srv/revival/data/payload"
    policy = "/var/lib/revival-state/raid-startup"
    shell(guest, "dmesg -n 1 && /usr/sbin/revival-state require")
    shell(guest, "mdadm --create /dev/md0 --metadata=1.0 --level=1 --raid-devices=2 "
          "--bitmap=internal --assume-clean --run /dev/sdb3 /dev/sdc3")
    shell(guest, f"mkfs.ext4 -q -U {DATA_UUID} /dev/md0 && mount /dev/md0 /srv/revival/data && "
          f"dd if=/dev/urandom of={payload} bs=1M count=4 && sha256sum {payload} >/tmp/payload.sha && "
          "sync && umount /srv/revival/data")
    shell(guest, 'array=$(mdadm --examine --export /dev/sdb3 | sed -n "s/^MD_UUID=//p") && '
          f'(umask 077; printf "readonly %s %s %s %s\n" "$array" {DATA_UUID} '
          f'{SERIALS[0]} {SERIALS[1]} >{policy}) && '
          f'! {helper} probe "$array" primary')
    # Keep a snapshot of the device as it would appear after a temporary loss.
    # This write targets only the detached virtual member, never an active MD slave.
    shell(guest, "dd if=/dev/sdc3 of=/tmp/original-member bs=1M && "
          "mdadm --manage /dev/md0 --fail /dev/sdc3 --remove /dev/sdc3 && "
          "test ! -e /sys/block/md0/slaves/sdc3 && "
          "dd if=/tmp/original-member of=/dev/sdc3 bs=1M conv=fsync && "
          "test \"$(cat /sys/block/md0/md/degraded)\" = 1")
    shell(guest, "mount /dev/md0 /srv/revival/data && sha256sum -c /tmp/payload.sha")
    shell(guest, f"dd if=/dev/urandom of={payload} bs=1M count=1 conv=notrunc,fsync && "
          f"sha256sum {payload} >/tmp/payload.sha")
    shell(guest, f'({helper} probe "$array" primary >/tmp/rejoin-plan || '
          f'{{ sh -x {helper} probe "$array" primary; false; }}) && cat /tmp/rejoin-plan && '
          'read -r fingerprint member slot </tmp/rejoin-plan && test "$member" = /dev/sdc3 && '
          'test "$slot" = 1')
    shell(guest, f'! {helper} apply "$array" primary {"0" * 64} && test ! -e /sys/block/md0/slaves/sdc3')
    # Record the same owner fields as the normal write-admission helper.
    shell(guest, '(umask 077; printf "%s %s %s %s %s\n" "$(cat /sys/block/md0/diskseq)" '
          f'"$(cat /sys/block/md0/dev)" "$array" {DATA_UUID} '
          '"$(awk \'$5=="/srv/revival/data" {print $1}\' /proc/self/mountinfo)" '
          '>/run/revival-raid-write.owner)')
    status = WRITER["action"](guest, "status")
    array, = status["arrays"]
    assert array["rejoin"] and array["rejoin_volume"] is None, array
    proposal = WRITER["plan"](guest, "rejoin-member", array_uuid=array["uuid"])
    assert proposal["member"] == "/dev/sdc3" and proposal["slot"] == 1 and "volume" not in proposal, proposal
    shell(guest, "echo 0 >/sys/block/md0/md/sync_max")
    WRITER["confirmed"](guest, proposal)
    shell(guest, 'for i in 1 2 3 4 5; do '
          'test "$(cat /sys/block/md0/md/sync_action)" = recover && break; sleep 1; done && '
          'test "$(cat /sys/block/md0/md/sync_action)" = recover')
    status = WRITER["action"](guest, "status")
    rebuilding, = status["arrays"]
    assert rebuilding["uuid"] == array["uuid"] and rebuilding["sync_action"] == "recover", rebuilding
    assert rebuilding["sync_progress"]["eta_seconds"] is None, rebuilding
    assert status["job"]["phase"] == "prepared" and status["job"]["array_uuid"] == array["uuid"], status["job"]
    shell(guest, "echo max >/sys/block/md0/md/sync_max")
    shell(guest, f'{NATIVE["WAIT"]} && {NATIVE["health"](2)} && sha256sum -c /tmp/payload.sha')
    shell(guest, f'! {helper} apply "$array" primary "$fingerprint" && '
          "umount /srv/revival/data && e2fsck -fn /dev/md0 && mdadm --stop /dev/md0 && "
          "mount -t ext4 -o ro,noload /dev/sdc3 /srv/revival/data && sha256sum -c /tmp/payload.sha && "
          "umount /srv/revival/data && "
          "rm /run/revival-raid-write.owner && "
          "/usr/sbin/revival-raid-startup start && sha256sum -c /tmp/payload.sha && "
          "/usr/sbin/revival-raid-startup stop")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("images", type=Path)
    parser.add_argument("--qemu", required=True)
    parser.add_argument("--console", required=True, type=Path)
    parser.add_argument("--busybox", required=True, type=Path, help="BusyBox extracted from the release image")
    parser.add_argument("--layout-helper", required=True, type=Path)
    parser.add_argument("--libcrypto", required=True, type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="revival-raid-rejoin-") as directory, args.console.open("w") as log:
        work = Path(directory)
        system = WRITER["VOLUMES"]["stage_system"](args.images, work, args.layout_helper, args.libcrypto)
        root = work / "root.ext4"
        FIXTURE["debugfs"](root, "rm /bin/busybox", write=True)
        FIXTURE["debugfs"](root, f"write {args.busybox.resolve()} /bin/busybox", write=True)
        FIXTURE["debugfs"](root, "set_inode_field /bin/busybox mode 0100755", write=True)
        target = "/usr/libexec/revival/storage-raid-rejoin"
        FIXTURE["debugfs"](root, f"write {HERE / 'storage-raid-rejoin'} {target}", write=True)
        FIXTURE["debugfs"](root, f"set_inode_field {target} mode 0100755", write=True)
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
        for index, serial in enumerate(SERIALS):
            member = work / f"member-{index}.raw"
            FIXTURE["mbr_disk"](member, 32 * MIB, [(0, 0, 0), (0, 0, 0), (0xfd, 2048, 63 * 1024 - 2048)])
            command += ["-drive", f"id=md{index},file={member},format=raw,if=none",
                        "-device", f"scsi-hd,bus=fixture.0,drive=md{index},serial={serial}"]
        FIXTURE["boot"](args.qemu, command, log, verify)
    print("PASS RAID1 original member rejoin, stale plan rejection, e2fsck and read-only reassembly")


if __name__ == "__main__":
    main()
