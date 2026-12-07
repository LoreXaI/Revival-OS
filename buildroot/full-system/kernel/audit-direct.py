#!/usr/bin/env python3
"""Check the stock two-slot boot contract using only local images."""

import argparse
import gzip
from hashlib import sha256
from pathlib import Path
import runpy
import sys

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO))
from architecture.phase4.audit_firstboot import archive_entries
from recovery.phase4.check_ram_map import check_decompression, check_dtb, legacy_payload

ROOTFS_BYTES = 9 << 20
ROOTFS_START = 0xA00000
ROOTFS_OFFSET = 0x400000
KERNEL_BYTES = 2 << 20


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", required=True, type=Path)
    parser.add_argument("--nor", required=True, type=Path)
    parser.add_argument("--rootfs", required=True, type=Path)
    args = parser.parse_args()

    directory = args.build / "artifacts"
    image_path = directory / "revival-direct.uImage"
    image = image_path.read_bytes()
    payload, load, entry = legacy_payload(image_path, 2, 0)
    zimage = (directory / "zImage").read_bytes()
    dtb = (directory / "kirkwood.dtb").read_bytes()
    if (payload != zimage + dtb or len(image) > KERNEL_BYTES
            or (load, entry) != (0x04000000, 0x04000000)):
        raise ValueError("wrapper does not fit or differs from the build components")
    body_size = check_dtb(image[64:], dtb)
    boot = args.build / "arch/arm/boot"
    resident = check_decompression(image[64:], body_size, args.build / "vmlinux",
                                   boot / "compressed/vmlinux")
    kernel_end = 0x8000 + resident
    if kernel_end > ROOTFS_START:
        raise ValueError("decompressed kernel overlaps the stock initramfs address")

    config = (directory / "linux.config").read_text().splitlines()
    if not {"CONFIG_BLK_DEV_INITRD=y", "CONFIG_RD_GZIP=y",
            "CONFIG_INITRAMFS_SOURCE=\"\"",
            "# CONFIG_INITRAMFS_FORCE is not set"} <= set(config):
        raise ValueError("profile cannot consume the external gzip initramfs")
    if "initrd=0xa00000,0x900000" not in next(line for line in config if line.startswith("CONFIG_CMDLINE=")):
        raise ValueError("unexpected external initramfs contract")

    rootfs = args.rootfs.read_bytes()
    if len(rootfs) > ROOTFS_BYTES or not gzip.decompress(rootfs).startswith(b"070701"):
        raise ValueError("expected a gzip/newc initramfs fitting RootFS1")
    padded = rootfs.ljust(ROOTFS_BYTES, b"\0")
    if padded != args.rootfs.with_name("RootFS1-stock.bin").read_bytes():
        raise ValueError("published RootFS1 does not match the gzip archive and zero padding")

    archive_modules = {name: data for name, _, _, data in archive_entries(args.rootfs)
                       if name.endswith(".ko")}
    release = (args.build / "include/config/kernel.release").read_text().strip()
    module_tree = args.build / "modroot"
    if bool(archive_modules) != ("CONFIG_MODULES=y" in config):
        raise ValueError("RootFS1 module presence differs from the kernel profile")
    for name, data in archive_modules.items():
        path = Path(name)
        if (path.parts[:3] != ("lib", "modules", release) or ".." in path.parts
                or (module_tree / path).read_bytes() != data):
            raise ValueError(f"RootFS1 contains a foreign module: {name}")

    replay = runpy.run_path(str(REPO / "recovery/firstboot-qualification/replay-candidate.py"))
    stock = replay["evidence"].read_shadow(args.nor)
    raw = stock[:ROOTFS_OFFSET] + padded + stock[ROOTFS_OFFSET + ROOTFS_BYTES:]
    vm = replay["Autoboot"](raw, image)
    vm.run("bootd")
    if not vm.returned or vm.stop_at != replay["LINUX_DISPATCH"] or vm.reg(2) != 2:
        raise ValueError("stock U-Boot did not reach Linux dispatcher")
    if bytes(vm.cpu.mem_read(vm.load, len(image) - 64)) != image[64:]:
        raise ValueError("bootloader kernel copy mismatch")
    if bytes(vm.cpu.mem_read(ROOTFS_START, ROOTFS_BYTES)) != padded:
        raise ValueError("bootloader initramfs copy mismatch")

    damaged = replay["Autoboot"](raw, image, corrupt=True)
    if damaged.run("bootd") != 1 or damaged.stop_at != replay["DONE"]:
        raise ValueError("stock bootloader accepted the corrupted kernel")
    print(f"PASS kernel={len(image)} B SHA-256={sha256(image).hexdigest()}")
    print(f"PASS resident kernel ends at {kernel_end:#010x}; initramfs starts at {ROOTFS_START:#010x}")
    print(f"PASS RootFS1={len(rootfs)} B before padding, padded SHA-256={sha256(padded).hexdigest()}")
    print(f"PASS {len(archive_modules)} matching modules for {release}")
    print("PASS stock U-Boot reaches dispatcher with both copies and rejects the damaged kernel")


if __name__ == "__main__":
    main()
