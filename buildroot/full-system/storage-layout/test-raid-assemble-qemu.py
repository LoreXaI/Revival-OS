#!/usr/bin/env python3
"""Exercise manual degraded assembly on disposable ARM926 SCSI images."""
import argparse
from pathlib import Path
import runpy
import shlex
import shutil
import subprocess
import tempfile


HERE = Path(__file__).resolve().parent
FIXTURE = runpy.run_path(str(HERE.parent / "test-raid-startup-qemu.py"))
WRITER = runpy.run_path(str(HERE / "test-storage-volume-writer-qemu.py"))
NATIVE = runpy.run_path(str(HERE / "test-native-raid-modes-qemu.py"))
MIB = FIXTURE["MIB"]
SERIALS = FIXTURE["SERIALS"]
DATA_UUID = FIXTURE["DATA_UUID"]
shell = FIXTURE["shell"]
PROFILES = {"raid5-3": (3, 1), "raid5-4": (4, 1), "raid6-4": (4, 2), "raid10-4": (4, 1)}


def verify(guest):
    helper = "/usr/libexec/revival/storage-raid-assemble"
    payload = "/srv/revival/data/payload"
    policy = "/var/lib/revival-state/raid-startup"
    owner = "/run/revival-raid-startup.owner"
    shell(guest, "dmesg -n 1 && /usr/sbin/revival-state require && "
          "mdadm --create /dev/md0 --metadata=1.0 --level=1 --raid-devices=2 "
          "--bitmap=none --assume-clean --run /dev/sdb3 /dev/sdc3")
    shell(guest, f"mkfs.ext4 -q -U {DATA_UUID} /dev/md0 && mount /dev/md0 /srv/revival/data && "
          f"dd if=/dev/urandom of={payload} bs=1M count=2 && sha256sum {payload} >/tmp/payload.sha && "
          "sync && umount /srv/revival/data && mdadm --stop /dev/md0")
    shell(guest, 'array=$(mdadm --examine --export /dev/sdb3 | sed -n "s/^MD_UUID=//p") && '
          f'(umask 077; printf "readonly %s %s %s %s\\n" "$array" {DATA_UUID} '
          f'{SERIALS[0]} {SERIALS[1]} >{policy}) && '
          f'! {helper} probe "$array" primary && test ! -e /sys/block/md0')
    # Remove the second disposable emulated disk after a clean stop.
    shell(guest, "sha256sum /dev/sdb3 >/tmp/raw.sha && printf '1\\n' >/sys/block/sdc/device/delete && "
          "test ! -e /sys/class/block/sdc")
    shell(guest, f'({helper} probe "$array" primary >/tmp/assemble-plan || '
          f'{{ sh -x {helper} probe "$array" primary; false; }}) && '
          'read -r fingerprint available expected </tmp/assemble-plan && '
          'test "$available:$expected" = 1:2')
    shell(guest, f'! {helper} apply "$array" primary {"0" * 64} && test ! -e /sys/block/md0')
    shell(guest, f'{helper} apply "$array" primary "$fingerprint" && '
          'test "$(cat /sys/block/md0/md/array_state)" = readonly && '
          'test "$(cat /sys/block/md0/md/degraded)" = 1 && '
          'test "$(cat /sys/block/md0/md/sync_action)" = idle && '
          'test "$(cat /sys/block/md0/ro)" = 1 && '
          'test -z "$(awk \'$5==\"/srv/revival/data\" || $3==\"9:0\" {print}\' /proc/self/mountinfo)" && '
          f'grep -q " $array unmounted$" {owner} && '
          '! /usr/sbin/revival-raid-startup status')
    shell(guest, 'mount -t ext4 -o ro,noload /dev/md0 /srv/revival/data && sha256sum -c /tmp/payload.sha && '
          'umount /srv/revival/data && /usr/sbin/revival-raid-startup stop && '
          f'test ! -e {owner} && test ! -e /sys/block/md0 && sha256sum -c /tmp/raw.sha')


def verify_secondary(guest, profile, modules):
    helper = "/usr/libexec/revival/storage-raid-assemble"
    volumes = "/usr/libexec/revival/storage-volumes"
    count, missing = PROFILES[profile]
    WRITER["new_profile"](guest, profile, modules)
    volume, = WRITER["action"](guest, "status")["volumes"]
    identifier = shlex.quote(volume["id"])
    target = shlex.quote(volume["mountpoint"])
    array = shlex.quote(volume["array_uuid"])
    owner = shlex.quote(f"/run/revival-raid-degraded-{volume['id']}")
    shell(guest, f"sha256sum {target}/marker >/tmp/payload.sha && test -s /tmp/payload.sha")
    WRITER["confirmed"](guest, WRITER["plan"](guest, "unmount-volume", volume=volume["id"]))
    available = " ".join(f"/dev/sd{letter}1" for letter in "bcde"[:count - missing])
    shell(guest, f'! {helper} probe {array} {identifier} && sha256sum {available} >/tmp/raw.sha')
    for letter in "bcde"[count - missing:count]:
        shell(guest, f"printf '1\\n' >/sys/block/sd{letter}/device/delete && test ! -e /sys/block/sd{letter}")
    shell(guest, f'({helper} probe {array} {identifier} >/tmp/assemble-plan || '
          f'{{ sh -x {helper} probe {array} {identifier}; false; }}) && '
          'read -r fingerprint available expected </tmp/assemble-plan && '
          f'test "$available:$expected" = {count - missing}:{count}')
    shell(guest, f'{helper} apply {array} {identifier} "$fingerprint" && '
          f'read -r generation number uuid <{owner} && '
          'md=$(readlink -f "/sys/dev/block/$number") && array_node=/dev/${md##*/} && '
          f'test "$uuid" = {array} && test "$(cat "$md/diskseq")" = "$generation" && '
          f'test "$(cat "$md/md/degraded")" = {missing} && '
          'test "$(cat "$md/md/array_state")" = readonly && test "$(cat "$md/ro")" = 1 && '
          'test "$(cat "$md/md/sync_action")" = idle && '
          'test -z "$(awk -v dev="$number" \'$3==dev {print}\' /proc/self/mountinfo)"')
    shell(guest, f'mount -t ext4 -o ro,noload "$array_node" {target} && sha256sum -c /tmp/payload.sha && '
          f'umount {target} && {volumes} shutdown && test ! -e {owner} && test ! -e "$md" && '
          'sha256sum -c /tmp/raw.sha')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("images", type=Path)
    parser.add_argument("--qemu", required=True)
    parser.add_argument("--console", required=True, type=Path)
    parser.add_argument("--profile", choices=PROFILES, help="test an additional registered volume")
    parser.add_argument("--layout-helper", type=Path)
    parser.add_argument("--libcrypto", type=Path)
    parser.add_argument("--busybox", type=Path)
    parser.add_argument("--module-tree", type=Path)
    args = parser.parse_args()
    if args.profile and not all((args.layout_helper, args.libcrypto, args.busybox, args.module_tree)):
        parser.error("--profile requires --layout-helper, --libcrypto, --busybox and --module-tree")
    with tempfile.TemporaryDirectory(prefix="revival-raid-assemble-") as directory, args.console.open("w") as log:
        work = Path(directory)
        system = (WRITER["VOLUMES"]["stage_system"](args.images, work, args.layout_helper, args.libcrypto)
                  if args.profile else FIXTURE["make_system"](args.images, work))
        root = work / "root.ext4"
        debugfs = FIXTURE["debugfs"]
        target = "/usr/libexec/revival"
        for folder in ("/usr/libexec", target):
            debugfs(root, f"mkdir {folder}", write=True)
        for name, mode in (("storage-raid-common.sh", "0100644"), ("storage-raid-assemble", "0100755")):
            debugfs(root, f"rm {target}/{name}", write=True)
            debugfs(root, f"write {HERE / name} {target}/{name}", write=True)
            debugfs(root, f"set_inode_field {target}/{name} mode {mode}", write=True)
        if args.profile:
            debugfs(root, "rm /bin/busybox", write=True)
            debugfs(root, f"write {args.busybox.resolve()} /bin/busybox", write=True)
            debugfs(root, "set_inode_field /bin/busybox mode 0100755", write=True)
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
        serials = tuple(f"REVIVAL-WRITER-{index}" for index in range(4)) if args.profile else SERIALS
        for index, serial in enumerate(serials):
            member = work / f"member-{index}.raw"
            if args.profile:
                with member.open("xb") as disk:
                    disk.truncate(80 * MIB)
            else:
                FIXTURE["mbr_disk"](member, 32 * MIB, [(0, 0, 0), (0, 0, 0), (0xfd, 2048, 63 * 1024 - 2048)])
            command += ["-drive", f"id=md{index},file={member},format=raw,if=none",
                        "-device", f"scsi-hd,bus=fixture.0,drive=md{index},serial={serial}"]
        if args.profile:
            modules = NATIVE["modules_for"](args.profile.split("-", 1)[0])
            directory = work / "modules"
            directory.mkdir()
            for entry in modules:
                shutil.copyfile(args.module_tree / entry, directory / Path(entry).name)
            image = work / "modules.raw"
            subprocess.run(["mkfs.ext4", "-Fq", "-d", directory, image, "16M"], check=True)
            command += ["-drive", f"id=modules,file={image},format=raw,if=none,readonly=on",
                        "-device", "scsi-hd,bus=fixture.0,drive=modules,serial=REVIVAL-MODULES"]
            FIXTURE["boot"](args.qemu, command, log, lambda guest: verify_secondary(guest, args.profile, modules))
        else:
            FIXTURE["boot"](args.qemu, command, log, verify)
    print(f"PASS degraded read-only assembly, digests and owned shutdown for {args.profile or 'primary RAID1'}")


if __name__ == "__main__":
    main()
