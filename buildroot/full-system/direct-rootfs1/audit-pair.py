#!/usr/bin/env python3
"""Validate the stock staging map and capsule against a direct Kirkwood build."""

import argparse
from pathlib import Path
import re
import sys
import zlib

from pack import UPDATE_DIRECTORY, UUID_PATTERN, maintenance_files, module_files, module_loader, rescue_init

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))
from architecture.phase4.audit_firstboot import archive_entries, verified_files
from recovery.phase4.check_ram_map import check_decompression, check_dtb, legacy_payload, validate_intervals

RFS_ADDR = 0x00A00000
RFS_SIZE = 0x00900000
KERNEL_SLOT = 0x00200000


def audit(build, rootfs, usb_root_uuid=None, usb_root_auto=False, usb_state=None, runtime=None, key=None, base=None):
    images = build / "artifacts"
    if not {"revival-direct.uImage", "kirkwood.dtb", "linux.config"} <= verified_files(images):
        raise ValueError("incomplete kernel bundle manifest")
    if not {"initramfs.cpio.gz", "RootFS1-stock.bin", "revival.uInitrd"} <= verified_files(rootfs):
        raise ValueError("incomplete RootFS1 manifest")
    config = dict(re.findall(r"^CONFIG_([A-Z0-9_]+)=(.*)$", (images / "linux.config").read_text(), re.M))
    if not all(config.get(option) == "y" for option in ("BLOCK", "BLK_DEV_INITRD", "RD_GZIP",
                                                       "ARM_APPENDED_DTB", "CMDLINE_FORCE")):
        raise ValueError("direct boot requires block, external gzip initramfs, appended DTB and forced args")
    if config.get("INITRAMFS_SOURCE") != '""':
        raise ValueError("a built-in archive could override or conceal the external RootFS1")
    for inactive in ("INITRAMFS_FORCE", "MTD", "MD_AUTODETECT", "DEVMEM", "DEVKMEM", "DEVPORT", "WATCHDOG"):
        if config.get(inactive) in {"y", "m"}:
            raise ValueError(f"unexpected direct kernel option: {inactive}")
    staging = ' rdinit=/init initrd=0xa00000,0x900000 panic=0"'
    console = ['"console=ttyS0,115200n8']
    if config.get("NULL_TTY") == "y":
        console.append('"console=ttynull')
    if config.get("CMDLINE") not in {line + staging for line in console}:
        raise ValueError("the forced command line does not identify the stock raw RootFS1 window")

    packed = (rootfs / "initramfs.cpio.gz").read_bytes()
    padded = (rootfs / "RootFS1-stock.bin").read_bytes()
    if len(padded) != RFS_SIZE or padded != packed.ljust(RFS_SIZE, b"\0"):
        raise ValueError("the 9 MiB slot must contain raw gzip and only zero padding")
    header_payload, load, entry = legacy_payload(rootfs / "revival.uInitrd", 3, 1)
    if header_payload != packed or (load, entry) != (RFS_ADDR + 64,) * 2:
        raise ValueError("wrapper does not match the independent ATAG staging alternative")
    stream = zlib.decompressobj(31)
    archive = stream.decompress(padded, (32 << 20) + 1)
    if not stream.eof or not archive.startswith(b"070701") or len(archive) > 32 << 20:
        raise ValueError("invalid expansion or CPIO format")

    payload, load, entry = legacy_payload(images / "revival-direct.uImage", 2, 0)
    if (load, entry) != (0x04000000,) * 2 or len(payload) + 64 > KERNEL_SLOT:
        raise ValueError("kernel wrapper does not fit the stock slot and execution window")
    dtb_offset = check_dtb(payload, (images / "kirkwood.dtb").read_bytes())
    resident = check_decompression(payload, dtb_offset, build / "vmlinux", build / "arch/arm/boot/compressed/vmlinux")
    validate_intervals([
        (0, 0x4000, "ATAG and low bootstrap"),
        (0x4000, 0x8000, "ARM early page table"),
        (0x8000, 0x8000 + resident, "resident kernel including BSS"),
        (0x800000, RFS_ADDR, "stock kernel copy"),
        (RFS_ADDR, RFS_ADDR + RFS_SIZE, "stock RootFS1 copy including zero padding"),
        (load, load + len(payload) + (4 << 20), "zImage, appended DTB and workspace"),
    ])

    entries = {name: (mode, device, data) for name, mode, device, data in archive_entries(rootfs / "initramfs.cpio.gz")}
    contents = {name: fields[-1] for name, fields in entries.items()}
    installed = None
    if base:
        if "initramfs.cpio.gz" not in verified_files(base):
            raise ValueError("unverified installed RootFS1 archive")
        original = {name: (mode, device, data) for name, mode, device, data in archive_entries(base / "initramfs.cpio.gz")}
        replacements = {"init", "bin/busybox", "sbin/revival-usb-root"}
        if any(entries.get(name) != item for name, item in original.items() if name not in replacements):
            raise ValueError("an existing RootFS1 entry outside the maintenance overlay changed")
        installed = original["init"][-1]
    if contents.get("init") != rescue_init(bool(usb_root_uuid), usb_root_auto, bool(usb_state), installed):
        raise ValueError("archive /init differs from the audited user-space policy")
    if b"revival-modules" in contents["init"] or {"bin/modprobe", "sbin/modprobe", "sbin/kexec"} & contents.keys():
        raise ValueError("unexpected module autoload or transition helper")
    masked = contents.get("etc/revival/modules/release")
    actual_modules = {name for name in contents if name.endswith(".ko")}
    checked_modules = set()
    groups = ["storage", "raid", "nfs", "cesa"]
    if usb_root_uuid:
        if (contents.get("etc/revival/usb-root-uuid") != (usb_root_uuid + "\n").encode()
                or contents.get("sbin/revival-usb-root") != (HERE / "usb-root").read_bytes()
                or "newroot" not in contents or not masked):
            raise ValueError("unexpected USB root policy or filesystem UUID")
        groups.append("usb-root")
    elif {"etc/revival/usb-root-uuid", "sbin/revival-usb-root"} & contents.keys():
        raise ValueError("an unrequested USB-root policy is present")
    maintenance_paths = {
        "etc/revival/usb-state-uuid", "state-maintenance", "sbin/revival-usb-maintenance-state",
        "sbin/revival-usb-maintenance",
    }
    if usb_state:
        expected = maintenance_files(runtime, key) | {
            "etc/revival/usb-state-uuid": (usb_state + "\n").encode(),
            "sbin/revival-usb-maintenance-state": (HERE / "maintenance-state").read_bytes(),
            "sbin/revival-usb-maintenance": (HERE / "maintenance-worker").read_bytes(),
        }
        if "state-maintenance" not in contents or any(contents.get(path) != data for path, data in expected.items()):
            raise ValueError("USB maintenance policy or runtime differs from its verified inputs")
        if {path for path in contents if path.startswith(UPDATE_DIRECTORY + "/")} != {
                path for path in expected if path.startswith(UPDATE_DIRECTORY + "/")}:
            raise ValueError("unexpected file in the USB maintenance runtime")
    elif maintenance_paths & contents.keys() or UPDATE_DIRECTORY in contents:
        raise ValueError("an unrequested USB maintenance profile is present")
    if masked:
        release = (build / "include/config/kernel.release").read_text().strip()
        if masked.decode().strip() != release or config.get("MODULES") != "y":
            raise ValueError("module set does not match the active kernel build")
        if contents.get("sbin/revival-modules") != module_loader(bool(usb_root_uuid)):
            raise ValueError("module loader differs from the audited user-space policy")
        if usb_root_uuid:
            _, expected, _ = module_files(build / "modroot/lib/modules" / release, usb_root=True)
            if contents.get("etc/revival/modules/usb-root") != expected["usb-root"].encode():
                raise ValueError("USB module group differs from the dependency closure")
        for group in groups:
            table = contents.get(f"etc/revival/modules/{group}", b"")
            for line in table.decode().splitlines():
                name, filename = line.split()
                if group == "storage" and name in {"md_mod", "raid1"}:
                    raise ValueError("storage group includes MD")
                member = f"lib/modules/{release}/{filename}"
                if contents[member] != (build / "modroot" / member).read_bytes():
                    raise ValueError(f"module bytes differ for {name}")
                checked_modules.add(member)
    if actual_modules != checked_modules:
        raise ValueError("module payload differs from the set in explicit groups")
    print(f"PASS {build.name}: kernel={len(payload) + 64:,} B raw-gzip={len(packed):,} B "
          f"expanded={len(archive):,} B matching modules={len(checked_modules)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kernel_build", type=Path)
    parser.add_argument("rootfs", type=Path)
    parser.add_argument("--usb-root-uuid")
    parser.add_argument("--usb-root-auto", action="store_true")
    parser.add_argument("--usb-state-uuid")
    parser.add_argument("--usb-update-runtime", type=Path)
    parser.add_argument("--usb-update-key", type=Path)
    parser.add_argument("--usb-update-base", type=Path)
    args = parser.parse_args()
    if args.usb_root_auto and not args.usb_root_uuid:
        parser.error("--usb-root-auto requires --usb-root-uuid")
    if args.usb_root_uuid and not re.fullmatch(UUID_PATTERN, args.usb_root_uuid):
        parser.error("--usb-root-uuid requires a lowercase UUID")
    if (args.usb_state_uuid or args.usb_update_runtime or args.usb_update_key) and not (
            args.usb_root_auto and args.usb_state_uuid and re.fullmatch(UUID_PATTERN, args.usb_state_uuid)
            and args.usb_state_uuid != args.usb_root_uuid and args.usb_update_runtime and args.usb_update_key):
        parser.error("USB maintenance requires automatic USB boot, a distinct lowercase state UUID, runtime and trust key")
    if args.usb_update_base and not args.usb_state_uuid:
        parser.error("an installed maintenance base requires --usb-state-uuid")
    audit(args.kernel_build, args.rootfs, args.usb_root_uuid, args.usb_root_auto,
          args.usb_state_uuid, args.usb_update_runtime, args.usb_update_key, args.usb_update_base)
