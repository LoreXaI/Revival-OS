#!/usr/bin/env python3
"""Check a native kexec bootstrap derived from the frozen physical first boot."""

import argparse
import gzip
from hashlib import sha256
import lzma
import os
from pathlib import Path
import re
import runpy
import shutil
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from architecture.phase4.audit_firstboot import archive_entries
from recovery.phase4.check_ram_map import check_decompression, check_dtb, read_symbols

SLOT_BYTES = 2 * 1024 * 1024
LOAD_ADDRESS = 0x04000000
STOCK_RAM_END = 0x20000000


def validate_config(config, policy):
    values = dict(re.findall(r"^CONFIG_(\w+)=(.*)$", config.read_text(), re.M))
    required = (*policy["REQUIRED"], "KEXEC")
    disallowed = (option for option in policy["DISALLOWED"] if option != "KEXEC")
    if not all(values.get(option) == "y" for option in required):
        raise ValueError("missing essential Kirkwood first-boot or native kexec option")
    if any(values.get(option) in {"y", "m"} for option in disallowed):
        raise ValueError("an unapproved storage, peripheral or kernel interface is enabled")
    if values.get("CMDLINE") != '"console=ttyS0,115200n8 rdinit=/init panic=0"':
        raise ValueError("unexpected forced kernel command line")
    if values.get("SERIAL_8250_NR_UARTS") != "1" or values.get("SERIAL_8250_RUNTIME_UARTS") != "1":
        raise ValueError("unexpected UART configuration")


def validate_archive(baseline, archive, inventory, validator):
    validator(archive, inventory)
    frozen = list(archive_entries(baseline))
    extended = list(archive_entries(archive))
    if len(extended) != len(frozen) + 1 or extended[:-1] != frozen:
        raise ValueError("the bootstrap changed a frozen first-boot file")
    path, mode, _, data = extended[-1]
    if path != "sbin/kexec" or mode != 0o100755 or not data.startswith(b"\x7fELF"):
        raise ValueError("unexpected appended binary")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("kernel", "initramfs", "inventory", "baseline", "output"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    args = parser.parse_args()
    os.umask(0o077)
    policy = runpy.run_path(str(ROOT / "recovery/firstboot-qualification/publish-candidate.py"))
    config = args.kernel / ".config"
    validate_config(config, policy)
    validate_archive(
        args.baseline / "initramfs.cpio.gz", args.initramfs, args.inventory, policy["verify_archive"]
    )
    kernel = args.kernel / "arch/arm/boot"
    dtb = args.baseline / "kirkwood.dtb"
    archive = gzip.decompress(args.initramfs.read_bytes())
    zimage = (kernel / "zImage").read_bytes()
    dtb_bytes = dtb.read_bytes()
    expanded = (kernel / "Image").read_bytes()
    if archive != (args.kernel / "usr/initramfs_inc_data").read_bytes() or expanded.count(archive) != 1:
        raise ValueError("the reviewed initramfs is not embedded exactly once")

    vmlinux = args.kernel / "vmlinux"
    symbols = read_symbols(vmlinux, {"machine_kexec_prepare", "sys_kexec_load", "sys_ni_syscall"})
    if symbols["sys_kexec_load"] == symbols["sys_ni_syscall"]:
        raise ValueError("native kexec syscall is a stub")
    decompressor = kernel / "compressed/vmlinux"
    symbols = read_symbols(decompressor, {"_start", "input_data", "input_data_end"})
    left = symbols["input_data"] - symbols["_start"]
    right = symbols["input_data_end"] - symbols["_start"]
    if not 0 <= left < right <= len(zimage) or lzma.decompress(zimage[left:right]) != expanded:
        raise ValueError("zImage XZ data differs from the linked kernel")

    payload = zimage + dtb_bytes
    body_end = check_dtb(payload, dtb_bytes)
    resident = check_decompression(payload, body_end, vmlinux, decompressor)
    if 0x8000 + resident > 0x800000 or LOAD_ADDRESS + len(payload) + 0x400000 > STOCK_RAM_END:
        raise ValueError("bootstrap exceeds the known stock RAM limits")
    wrapped = policy["nor"].legacy(payload, 2, 0, LOAD_ADDRESS, b"Revival TS419P+ bootstrap")
    if len(wrapped) > SLOT_BYTES:
        raise ValueError(f"uImage is {len(wrapped)} B and exceeds {SLOT_BYTES}-byte NOR slot")

    args.output.mkdir(mode=0o700)
    image = args.output / "revival-bootstrap.uImage"
    image.write_bytes(wrapped)
    for source, name in (
        (config, "kirkwood.config"),
        (dtb, "kirkwood.dtb"),
        (args.initramfs, "initramfs.cpio.gz"),
        (args.inventory, "initramfs.tsv"),
    ):
        shutil.copyfile(source, args.output / name)
    files = list(sorted(args.output.iterdir()))
    (args.output / "SHA256SUMS").write_text(
        "".join(f"{sha256(path.read_bytes()).hexdigest()}  {path.name}\n" for path in files)
    )
    print("PASS frozen DTB and initramfs files, native kexec, XZ, no storage or PIC access")
    print(f"uImage {len(wrapped)} B, stock NOR margin {SLOT_BYTES - len(wrapped)} B")
    print(f"SHA-256 {sha256(wrapped).hexdigest()}")


if __name__ == "__main__":
    main()
