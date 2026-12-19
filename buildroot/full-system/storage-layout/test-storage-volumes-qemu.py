#!/usr/bin/env python3
"""Exercise the additional-volume lifecycle beside an independent RAID1 in ARM926."""

import argparse
from pathlib import Path
import runpy
import shutil
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
FIXTURE = runpy.run_path(str(HERE.parent / "test-raid-startup-qemu.py"))
MIB = FIXTURE["MIB"]
SHELL = FIXTURE["shell"]
HELPER = "/usr/libexec/revival/storage-volumes"
INIT = "/etc/init.d/S38revival-storage-volumes"
PRIMARY = "ba345678-1234-1234-1234-123456789012"
SECONDARY = "bb345678-1234-1234-1234-123456789012"
REPLACEMENT = "cc345678-1234-1234-1234-123456789012"
MEMBERS = [f"3345678{index}-1234-1234-1234-123456789012" for index in range(4)]
MEDIA_SERVICE = "/usr/sbin/revival-media"
MEDIA_FIXTURE = """#!/bin/sh
set -eu
root_file=/run/fixture-media-root
identity=/run/revival-media/volume-id
case "$1" in
    config-active) if [ -f "$identity" ]; then echo running; fi ;;
    volume-root) cat "$root_file" ;;
    start)
        root=$(cat "$root_file")
        mkdir -p /run/revival-media
        umask 077
        awk -v target="$root" '$5==target {print $1, $3}' /proc/self/mountinfo >"$identity"
        echo start >>/run/fixture-media-actions
        ;;
    shutdown)
        rm -f "$identity"
        echo shutdown >>/run/fixture-media-actions
        ;;
esac
"""


def stage_system(images, work, layout_helper, libcrypto, with_media=False):
    system = FIXTURE["make_system"](images, work)
    root = work / "root.ext4"
    debugfs = FIXTURE["debugfs"]
    for path in ("/usr/libexec", "/usr/libexec/revival", "/srv/revival/volumes"):
        debugfs(root, f"mkdir {path}", write=True)
    programs = [(HERE / "storage-volumes", HELPER), (HERE / "S38revival-storage-volumes", INIT),
                (HERE / "storage-raid-common.sh", "/usr/libexec/revival/storage-raid-common.sh"),
                (layout_helper, "/usr/libexec/revival/storage-layout"), (libcrypto, "/usr/lib/libcrypto.so.3")]
    if with_media:
        media = work / "fixture-media"
        media.write_text(MEDIA_FIXTURE)
        programs.append((media, MEDIA_SERVICE))
    for source, path in programs:
        debugfs(root, f"write {source.resolve()} {path}", write=True)
        debugfs(root, f"set_inode_field {path} mode 0100755", write=True)
    with system.open("r+b") as disk, root.open("rb") as filesystem:
        disk.seek(MIB)
        shutil.copyfileobj(filesystem, disk)
    return system


def primary(guest):
    SHELL(guest, "test -d /srv/revival/data && mdadm --create /dev/md0 --metadata=1.0 --level=1 "
          "--raid-devices=2 --bitmap=none --assume-clean --run /dev/sdb1 /dev/sdc1 && "
          f"mkfs.ext4 -Fq -U {PRIMARY} /dev/md0 && mount /dev/md0 /srv/revival/data && "
          "printf '%s\\n' primary >/srv/revival/data/kept")


def first_boot(guest):
    primary(guest)
    SHELL(guest, f'{HELPER} check-new /dev/sdd /dev/sde && ! {HELPER} check-new /dev/sda /dev/sde && '
          f'! {HELPER} check-new /dev/sdd /dev/sdd')
    SHELL(guest, f"{HELPER} list | grep -Fx '{{\"volumes\":[]}}' && "
          "mdadm --create /dev/md2 --metadata=1.0 --level=1 --raid-devices=2 --bitmap=none "
          "--assume-clean --run /dev/sdd1 /dev/sde1 && "
          f"mkfs.ext4 -Fq -U {SECONDARY} /dev/md2")
    SHELL(guest, 'cat /sys/class/block/md2/md/uuid && blkid /dev/md2 && '
          f'/usr/libexec/revival/storage-layout partuuid /dev/sdd 1 | grep -Fx {MEMBERS[2]}')
    SHELL(guest, "md_uuid=$(mdadm --detail --export /dev/md2 | sed -n 's/^MD_UUID=//p') && "
          f"! {HELPER} register Wrong raid1 \"$md_uuid\" {SECONDARY} {MEMBERS[0]} {MEMBERS[3]} && "
          f"second=$({HELPER} register Archive raid1 \"$md_uuid\" {SECONDARY} {MEMBERS[2]} {MEMBERS[3]}) && "
          "test -n \"$second\" && printf '%s\\n' \"$second\" >/var/lib/revival-state/test-volume-id && "
          f"{HELPER} list | grep -F '\"mounted\":false' && {HELPER} mount \"$second\" && "
          f"{HELPER} list | grep -F '\"mounted\":true' && "
          'secondary=/srv/revival/volumes/$second && printf "%s\\n" secondary >"$secondary/kept"')
    SHELL(guest, f'target=$({HELPER} maintenance-targets "$second") && set -- $target && '
          'test "$#:$1:$2:$3" = "6:$second:Archive:raid1" && '
          'test -d "$4/md" && test "$6" = "$(cat "$4/diskseq")" && '
          'test "$target" = "$(' + HELPER + ' maintenance-targets)" && '
          'mkdir -p "/run/revival-storage-maintenance/$second" && '
          'touch "/run/revival-storage-maintenance/$second/active" && '
          f'! {HELPER} unmount "$second" && '
          'rm "/run/revival-storage-maintenance/$second/active"')
    SHELL(guest, 'attrs="$4/md" && echo 512 >"$attrs/sync_max" && echo check >"$attrs/sync_action" && '
          'test "$(cat "$attrs/sync_action")" = check && '
          f'! {HELPER} unmount "$second" && '
          'test "$(cat "$attrs/sync_action")" = check && grep -qx secondary "$secondary/kept" && '
          'echo idle >"$attrs/sync_action" && echo max >"$attrs/sync_max"')
    SHELL(guest, 'record=/var/lib/revival-state/storage-volumes/$second && cp -p "$record" /tmp/owner-registry && '
          f'sed "s/{MEMBERS[2]}/{MEMBERS[0]}/" /tmp/owner-registry >"$record" && '
          f'target=$({HELPER} maintenance-targets "$second") && test -z "$target" && '
          'cat /tmp/owner-registry >"$record" && rm /tmp/owner-registry && '
          f'{HELPER} maintenance-targets "$second" | grep -F "$second Archive raid1 "')
    SHELL(guest, f'! {HELPER} check-new /dev/sdd /dev/sde')
    SHELL(guest, 'printf "%s\\n" "$secondary" >/run/fixture-media-root && '
          f'{MEDIA_SERVICE} start && rm /run/fixture-media-actions')
    SHELL(guest, 'mkdir -p /tmp/volume-alias && mount --bind "$secondary" /tmp/volume-alias && '
          f'! {HELPER} unmount "$second" && grep -qx secondary /tmp/volume-alias/kept && '
          f'target=$({HELPER} maintenance-targets "$second") && test -z "$target" && '
          f'{HELPER} list | grep -F \'"mounted":null\' && '
          'test ! -e /run/fixture-media-actions && umount /tmp/volume-alias')
    SHELL(guest, '(cd "$secondary" && exec sleep 120) & fixture_pid=$!; '
          f'sleep 1 && ! {HELPER} unmount "$second" && grep -qx secondary "$secondary/kept" && '
          'test ! -e /run/revival-media/volume-id && '
          f'{HELPER} recover "$second" && test -s /run/revival-media/volume-id && '
          'test "$(cat /run/fixture-media-actions)" = "$(printf \'shutdown\\nstart\')" && '
          'kill "$fixture_pid" && { wait "$fixture_pid" 2>/dev/null || true; }')
    SHELL(guest, f'{HELPER} list | grep -F \'"mounted":true\' && '
          f'{HELPER} unmount "$second" && test ! -e /sys/class/block/md2 && '
          f'target=$({HELPER} maintenance-targets "$second") && test -z "$target" && '
          'test ! -e "/run/revival-volume-owner-$second"')
    SHELL(guest, 'record=/var/lib/revival-state/storage-volumes/$second && cp -p "$record" /tmp/volume-record && '
          f'sed "s/{SECONDARY}/{REPLACEMENT}/" /tmp/volume-record >"$record" && '
          f'! {HELPER} mount "$second" && test ! -e /sys/class/block/md1 && '
          'cat /tmp/volume-record >"$record" && '
          'mount -o remount,ro,nosuid,nodev,noexec,relatime /sys && '
          'grep -qx primary /srv/revival/data/kept && '
          f'{HELPER} mount "$second" && grep -qx secondary "$secondary/kept" && '
          'test "$(cat /run/fixture-media-actions)" = "$(printf \'shutdown\\nstart\\nshutdown\\nstart\')"')
    SHELL(guest, "awk '$5==\"/sys\" && $6~/^ro[,]/ && $NF==\"ro\"{ok=1} END{exit !ok}' /proc/self/mountinfo && "
          'umount /srv/revival/data && mdadm --stop /dev/md0')
    print("PASS additional RAID1 registration, independent mount, busy rollback and isolation")


def second_boot(guest):
    SHELL(guest, 'second=$(cat /var/lib/revival-state/test-volume-id) && secondary=/srv/revival/volumes/$second && '
          'grep -qx secondary "$secondary/kept" && test ! -e /sys/class/block/md0 && '
          f'{HELPER} list | grep -F \'"mounted":true\' && '
          f'{HELPER} maintenance-targets "$second" | grep -F "$second Archive raid1 "')
    SHELL(guest, 'mdadm --assemble --readonly --run /dev/md0 /dev/sdb1 /dev/sdc1 && '
          'mount -t ext4 -o ro,noload /dev/md0 /srv/revival/data && grep -qx primary /srv/revival/data/kept && '
          f'! {HELPER} begin-format "$second" && '
          'array=$(awk -v path="$secondary" \'$2==path {print $1}\' /proc/mounts) && test -b "$array" && '
          'mdadm --manage "$array" --fail /dev/sde1 --remove /dev/sde1 && '
          'test "$(cat /sys/class/block/${array##*/}/md/degraded)" = 1 && '
          f'{HELPER} unmount "$second" && test ! -e /sys/class/block/${{array##*/}} && '
          'grep -qx primary /srv/revival/data/kept')
    SHELL(guest,
          'mdadm --assemble --run /dev/md2 /dev/sdd1 && mdadm --manage /dev/md2 --add /dev/sde1 && '
          '(mdadm --wait /dev/md2 || test "$(cat /sys/class/block/md2/md/sync_action)" = idle) && '
          'test "$(cat /sys/class/block/md2/md/degraded)" = 0 && '
          'echo frozen >/sys/class/block/md2/md/sync_action && '
          'test "$(cat /sys/class/block/md2/md/sync_action)" = frozen')
    SHELL(guest,
          'record=/var/lib/revival-state/storage-volumes/$second && cp -p "$record" /tmp/pre-format-record && '
          f'! {HELPER} mount "$second" && ! {HELPER} begin-format "$second" && '
          'cmp "$record" /tmp/pre-format-record && test -b /dev/md2 && '
          'echo idle >/sys/class/block/md2/md/sync_action')
    SHELL(guest,
          'attrs=/sys/class/block/md2/md && mkdir /tmp/md-attrs /tmp/md-shadow && '
          'mount --bind "$attrs" /tmp/md-attrs && '
          'for file in /tmp/md-attrs/*; do [ "${file##*/}" = degraded ] || ln -s "$file" /tmp/md-shadow/; done && '
          'mount --bind /tmp/md-shadow "$attrs" && test ! -e "$attrs/degraded" && '
          f'! {HELPER} mount "$second" && ! {HELPER} begin-format "$second" && '
          'cmp "$record" /tmp/pre-format-record && test -b /dev/md2 && '
          'umount "$attrs" && umount /tmp/md-attrs && mdadm --stop /dev/md2')
    print("PASS verified degraded unmount, frozen/missing-state refusal and unchanged volume registration")
    SHELL(guest,
          f'device=$({HELPER} begin-format "$second") && test -b "$device" && '
          f'! {HELPER} mount "$second" && ! {HELPER} adopt "$second" {REPLACEMENT} && '
          f'mkfs.ext4 -Fq -U {REPLACEMENT} "$device" && {HELPER} adopt "$second" {REPLACEMENT} && '
          f'{HELPER} mount "$second" && test -d "$secondary/lost+found" && test ! -e "$secondary/kept" && '
          'grep -qx primary /srv/revival/data/kept && '
          f'{HELPER} unmount "$second"')
    SHELL(guest, f'{HELPER} format "$second" {REPLACEMENT} thorough none >/tmp/formatted-uuid && '
          f'formatted=$(cat /tmp/formatted-uuid) && test "$formatted" != {REPLACEMENT} && '
          f'{HELPER} list | grep -F "$formatted" && {HELPER} mount "$second" && '
          'printf "%s\\n" recreate >"$secondary/kept"')
    SHELL(guest, f'! {HELPER} recreate "$second" "$formatted" quick none && {HELPER} unmount "$second" && '
          f"old_array=$({HELPER} list | cut -d '\"' -f18) && test -n \"$old_array\" && "
          f'{HELPER} recreate "$second" "$formatted" quick surface >/tmp/recreated-uuid')
    SHELL(guest, 'recreated=$(cat /tmp/recreated-uuid) && test "$recreated" != "$formatted" && '
          f'{HELPER} list | grep -F "$recreated" && ! {HELPER} list | grep -F "$old_array" && '
          f'{HELPER} mount "$second" && test ! -e "$secondary/kept" && {HELPER} unmount "$second" && '
          'grep -qx primary /srv/revival/data/kept && umount /srv/revival/data && mdadm --stop /dev/md0')
    print("PASS boot restore, guarded formatting, UUID adoption, atomic format and RAID1 recreation")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("images", type=Path)
    parser.add_argument("--qemu", required=True)
    parser.add_argument("--console", required=True, type=Path)
    parser.add_argument("--layout-helper", required=True, type=Path)
    parser.add_argument("--libcrypto", required=True, type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="revival-storage-volumes-") as temp, args.console.open("w") as log:
        work = Path(temp)
        system = stage_system(args.images, work, args.layout_helper, args.libcrypto, with_media=True)
        command = ["-M", "versatilepb", "-cpu", "arm926", "-m", "256", "-nographic", "-no-reboot",
                   "-kernel", str(args.images / "zImage"), "-dtb", str(args.images / "versatile-pb.dtb"),
                   "-drive", f"file={system},if=scsi,format=raw", "-audio", "none",
                   "-append", "root=/dev/sda1 rootwait ro rootflags=noload console=ttyAMA0,115200",
                   "-netdev", "user,id=lab,restrict=on", "-device", "rtl8139,netdev=lab,romfile=",
                   "-device", "lsi53c895a,id=fixture"]
        for index, uuid in enumerate(MEMBERS):
            disk = work / f"member-{index}.raw"
            with disk.open("xb") as stream:
                stream.truncate(64 * MIB)
            subprocess.run(["sgdisk", "-n", "1:2048:0", "-t", "1:fd00", "-u", f"1:{uuid}", str(disk)],
                           check=True, stdout=subprocess.DEVNULL)
            command.extend(["-drive", f"id=md{index},file={disk},format=raw,if=none", "-device",
                            f"scsi-hd,bus=fixture.0,drive=md{index},serial=REVIVAL-VOLUME-{index}"])
        FIXTURE["boot"](args.qemu, command, log, first_boot)
        FIXTURE["boot"](args.qemu, command, log, second_boot)


if __name__ == "__main__":
    main()
