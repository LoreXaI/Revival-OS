#!/usr/bin/env python3
"""Verify Linux MD and mdadm directly in ARM926 with disposable disks."""

import argparse
from pathlib import Path
import runpy
import shutil
import subprocess
import tempfile


FIXTURE = runpy.run_path(str(Path(__file__).resolve().parents[1] / "test-raid-startup-qemu.py"))
shell, boot, make_system, mbr_disk = (FIXTURE[key] for key in ("shell", "boot", "make_system", "mbr_disk"))
MODULES = {
    "raid0": ("drivers/md/raid0.ko",),
    "raid10": ("drivers/md/raid10.ko",),
    "parity": (
        "lib/libcrc32c.ko",
        "lib/raid6/raid6_pq.ko",
        "crypto/xor.ko",
        "crypto/async_tx/async_tx.ko",
        "crypto/async_tx/async_memcpy.ko",
        "crypto/async_tx/async_xor.ko",
        "crypto/async_tx/async_pq.ko",
        "crypto/async_tx/async_raid6_recov.ko",
        "drivers/md/raid456.ko",
    ),
}
MD = "/sys/block/md0/md"
PAYLOAD = "/srv/revival/data/payload"
MEMBERS = [f"/dev/sd{letter}3" for letter in "bcde"]
WAIT = f'(mdadm --wait /dev/md0 || test "$(cat {MD}/sync_action)" = idle)'


def modules_for(level):
    return MODULES.get("parity" if level in {"raid5", "raid6", "raid1-to-raid5"} else level, ())


def health(expected_devices):
    return (
        f'test "$(cat {MD}/raid_disks)" = {expected_devices} && '
        f'test "$(cat {MD}/degraded)" = 0 && test "$(cat {MD}/sync_action)" = idle'
    )


def verify(guest, level):
    modules = modules_for(level)
    migration = level == "raid1-to-raid5"
    if migration:
        level = "raid1"
    devices = {"raid0": 2, "raid1": 2, "raid10": 4, "raid5": 3, "raid6": 4}[level]
    relevant = " ".join(MEMBERS[:devices])
    shell(guest, "uname -r && mdadm --version && test ! -e /sys/block/md0")
    if modules:
        shell(guest, "mkdir -p /tmp/raid-modules && mount -o ro,noload /dev/sdf /tmp/raid-modules")
        for module in modules:
            shell(guest, f"insmod /tmp/raid-modules/{Path(module).name}")
        shell(guest, "umount /tmp/raid-modules")

    layout = " --layout=n2 --chunk=64" if level == "raid10" else ""
    metadata = "1.0" if level == "raid1" else "1.2"
    bitmap = " --bitmap=none" if level != "raid0" else ""
    wait = f" && {WAIT} && {health(devices)}" if level != "raid0" else ""
    shell(
        guest,
        f"mdadm --create /dev/md0 --metadata={metadata} --level={level} --raid-devices={devices}"
        f"{layout}{bitmap} --run {relevant}{wait} && cat /proc/mdstat",
    )
    shell(
        guest,
        f"mkfs.ext4 -q /dev/md0 && mount /dev/md0 /srv/revival/data && "
        f"dd if=/dev/urandom of={PAYLOAD} bs=1M count=8 && sync && "
        f"sha256sum {PAYLOAD} >/tmp/before && cat /sys/block/md0/size >/tmp/md-size",
    )
    if migration:
        devices = 3
        relevant = " ".join(MEMBERS[:devices])
        shell(
            guest,
            f"mdadm --add /dev/md0 {MEMBERS[2]} && mdadm --grow /dev/md0 --level=5 --raid-devices={devices} "
            f'--backup-file=/tmp/reshape-backup && {WAIT} && {health(devices)} && '
            f'test "$(cat {MD}/level)" = raid5 && test "$(cat /sys/block/md0/size)" -gt "$(cat /tmp/md-size)" '
            "&& sha256sum -c /tmp/before && cat /proc/mdstat",
        )
        print("PASS RAID1 1.0 to RAID5 takeover and growth with unchanged mounted ext4 payload hash")
        level = "raid5"
    elif level == "raid1":
        for devices in (3, 4):
            member = MEMBERS[devices - 1]
            shell(
                guest,
                f"mdadm --add /dev/md0 {member} && mdadm --grow /dev/md0 --raid-devices={devices} && "
                f'{WAIT} && {health(devices)} && test "$(cat /sys/block/md0/size)" = "$(cat /tmp/md-size)" '
                "&& sha256sum -c /tmp/before && cat /proc/mdstat",
            )
            print(f"PASS RAID1 growth to {devices} members, unchanged capacity and mounted ext4 payload hash")
        relevant = " ".join(MEMBERS)

    if level != "raid0":
        if level in {"raid5", "raid6"}:
            shell(
                guest,
                f"printf 'check\\n' > {MD}/sync_action && {WAIT} && {health(devices)} && "
                f'test "$(cat {MD}/last_sync_action)" = check && '
                f'test "$(cat {MD}/mismatch_cnt)" = 0',
            )
            print(f"PASS {level.upper()} parity check without mismatches")
        removed = " ".join(MEMBERS[devices - (2 if level == "raid6" else 1):devices])
        degraded = 2 if level == "raid6" else 1
        shell(
            guest,
            f"mdadm --manage /dev/md0 --fail {removed} --remove {removed} && "
            f'test "$(cat {MD}/degraded)" = {degraded} && sha256sum -c /tmp/before && '
            f"mdadm --add /dev/md0 {removed} && {WAIT} && {health(devices)} && sha256sum -c /tmp/before",
        )
        print(f"PASS {level.upper()} degraded read and rebuild ({degraded} removed)")

    shell(
        guest,
        f"umount /srv/revival/data && e2fsck -fn /dev/md0 && mdadm --stop /dev/md0 && "
        f"mdadm --assemble --readonly /dev/md0 {relevant} && mount -o ro,noload /dev/md0 /srv/revival/data "
        "&& sha256sum -c /tmp/before && umount /srv/revival/data && mdadm --stop /dev/md0",
    )
    print(f"PASS {level.upper()} e2fsck and read-only reassembly")


def run_level(level, args, log):
    with tempfile.TemporaryDirectory(prefix="revival-md-lab-") as directory:
        work = Path(directory)
        system = make_system(args.images, work)
        command = [
            "-M", "versatilepb", "-cpu", "arm926", "-m", "256", "-nographic", "-no-reboot",
            "-kernel", str(args.images / "zImage"), "-dtb", str(args.images / "versatile-pb.dtb"),
            "-drive", f"file={system},if=scsi,format=raw", "-audio", "none",
            "-append", "root=/dev/sda1 rootwait ro rootflags=noload console=ttyAMA0,115200",
            "-netdev", "user,id=lab,restrict=on", "-device", "rtl8139,netdev=lab,romfile=",
            "-device", "lsi53c895a,id=fixture",
        ]
        for index in range(4):
            disk = work / f"member-{index}.raw"
            mbr_disk(disk, 32 * 1024**2, [(0, 0, 0), (0, 0, 0), (0xfd, 2048, 63 * 1024 - 2048)])
            command.extend(("-drive", f"id=md{index},file={disk},format=raw,if=none",
                            "-device", f"scsi-hd,bus=fixture.0,drive=md{index},serial=FIXTURE-{index}"))
        if level != "raid1":
            modules = work / "modules"
            modules.mkdir()
            for entry in modules_for(level):
                shutil.copyfile(args.module_tree / entry, modules / Path(entry).name)
            image = work / "modules.raw"
            subprocess.run(
                ["mkfs.ext4", "-Fq", "-d", modules, image, "16M"], check=True, stdout=subprocess.DEVNULL,
            )
            command.extend(("-drive", f"id=modules,file={image},format=raw,if=none,readonly=on",
                            "-device", "scsi-hd,bus=fixture.0,drive=modules,serial=FIXTURE-MODULES"))
        boot(str(args.qemu), command, log, lambda guest: verify(guest, level))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("images", type=Path)
    parser.add_argument("--qemu", type=Path, required=True)
    parser.add_argument("--console", type=Path, required=True)
    parser.add_argument("--module-tree", type=Path, help="modules built for the guest kernel")
    parser.add_argument("--level", choices=("raid1", "raid10", "raid5", "raid6", "raid0", "raid1-to-raid5"), action="append")
    args = parser.parse_args()
    levels = args.level or (["raid1", "raid10", "raid5", "raid6", "raid0"] if args.module_tree else ["raid1"])
    if args.module_tree is None and any(level != "raid1" for level in levels):
        parser.error("--module-tree is required for levels absent from the RAID1 fixture kernel")
    with args.console.open("w") as log:
        for level in levels:
            run_level(level, args, log)


if __name__ == "__main__":
    main()
