#!/usr/bin/env python3
"""Verify the linked, provisioned Kirkwood artifacts and build the exact uImage."""

import argparse
import gzip
from hashlib import sha256
from importlib.machinery import SourceFileLoader
import lzma
from pathlib import Path
import os
import re
import shutil
import stat
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from architecture.phase4.audit_firstboot import archive_entries
from recovery.phase4.check_ram_map import check_decompression, check_dtb, read_symbols

nor = SourceFileLoader("nor_model", str(ROOT / "recovery/nor-lab/simulate.py")).load_module()
mask = SourceFileLoader("firstboot_dtb", str(Path(__file__).with_name("prepare-dtb.py"))).load_module()
REQUIRED = (
    "ARCH_MULTI_V5", "CPU_FEROCEON", "CACHE_FEROCEON_L2", "MACH_KIRKWOOD", "ARM_APPENDED_DTB",
    "CMDLINE_FORCE", "INITRAMFS_FORCE", "BLK_DEV_INITRD", "PACKET", "INET", "MV643XX_ETH",
    "MVMDIO", "MARVELL_PHY", "DEVTMPFS", "KIRKWOOD_THERMAL", "KERNEL_XZ",
)
DISALLOWED = (
    "ARM_ATAG_DTB_COMPAT", "KEXEC", "KEXEC_FILE", "MODULES", "BLOCK", "SCSI", "ATA",
    "MD", "MTD", "SPI", "PCI_MVEBU", "USB_SUPPORT", "DEVMEM", "DEVPORT", "PROC_KCORE",
    "GPIO_CDEV", "GPIO_SYSFS", "POWER_RESET", "WATCHDOG", "I2C", "RTC_CLASS", "IPV6",
    "HW_RANDOM", "RANDOM_TRUST_BOOTLOADER", "RANDOM_TRUST_CPU",
)


def check_policy(config):
    values = dict(re.findall(r"^CONFIG_(\w+)=(.*)$", config.read_text(), re.M))
    assert all(values.get(name) == "y" for name in REQUIRED)
    assert all(values.get(name) not in {"y", "m"} for name in DISALLOWED)
    assert values.get("CMDLINE") == '"console=ttyS0,115200n8 rdinit=/init panic=0"'
    assert values.get("SERIAL_8250_NR_UARTS") == values.get("SERIAL_8250_RUNTIME_UARTS") == "1"


def verify_archive(path, inventory):
    expected = {row.rsplit("\t", 1)[1].lstrip("/"): row.split("\t")[:4]
                for row in inventory.read_text().splitlines()[1:]}
    assert len(expected) == len(inventory.read_text().splitlines()) - 1
    for name, mode, device, data in archive_entries(path):
        kind, permissions, length, digest = expected.pop(name)
        assert stat.S_IMODE(mode) == int(permissions, 8)
        if kind == "file":
            assert stat.S_ISREG(mode) and len(data) == int(length)
            if digest != "credential":
                assert sha256(data).hexdigest() == digest
        elif kind == "dir":
            assert stat.S_ISDIR(mode)
        elif kind == "link":
            assert stat.S_ISLNK(mode) and data == digest.encode() + b"\0"
        else:
            assert stat.S_ISCHR(mode) and device == tuple(map(int, kind.removeprefix("char ").split(":")))
    assert not expected


def dt_policy(fdtget, path, inventory):
    def prop(node, key, style="s"):
        return subprocess.check_output([fdtget, "-t", style, path, node, key], text=True).strip()
    def properties(node):
        return subprocess.check_output([fdtget, "-p", path, node], text=True).split()
    assert prop("/", "compatible").split() == ["qnap,ts419", "marvell,kirkwood"]
    assert prop("/memory", "reg", "x").split() == ["0", "20000000"]
    assert not {"rng-seed", "linux,initrd-start", "linux,initrd-end"} & set(properties("/chosen"))
    for node in mask.DISABLED:
        assert prop(node, "status") == "disabled"
    for port, mac in zip(mask.PORTS, mask.read_macs(inventory), strict=True):
        assert prop(port.rsplit("/", 1)[0], "status") == "okay"
        values = tuple(int(octet, 16) for octet in prop(port, "local-mac-address", "bx").split())
        assert values == tuple(int(octet, 16) for octet in mac)
    assert prop(f"{mask.SOC}/mdio-bus@72004", "status") == "okay"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("build", "dtb", "pack", "fdtget", "ethernet-inventory", "output"):
        parser.add_argument("--" + key, required=True, type=Path)
    args = parser.parse_args()
    config = args.build / "linux.config"
    check_policy(config)
    archive = args.pack / "initramfs.cpio.gz"
    inventory = args.pack / "initramfs.tsv"
    verify_archive(archive, inventory)
    dt_policy(args.fdtget, args.dtb, args.ethernet_inventory)
    raw = gzip.decompress(archive.read_bytes())
    zimage = (args.build / "zImage").read_bytes()
    dtb = args.dtb.read_bytes()
    uncompressed = (args.build / "Image").read_bytes()
    assert raw == (args.build / "initramfs_inc_data").read_bytes() and uncompressed.count(raw) == 1
    marks = read_symbols(args.build / "decompressor.elf", {"_start", "input_data", "input_data_end"})
    start = marks["input_data"] - marks["_start"]
    stop = marks["input_data_end"] - marks["_start"]
    stream = lzma.LZMADecompressor(format=lzma.FORMAT_XZ)
    assert 0 <= start < stop <= len(zimage)
    assert stream.decompress(zimage[start:stop], max_length=16 << 20) == uncompressed and stream.eof
    payload = zimage + dtb
    end = check_dtb(payload, dtb)
    resident = check_decompression(payload, end, args.build / "vmlinux", args.build / "decompressor.elf")
    assert 0x8000 + resident <= 0x800000, "kernel resident overlaps stock staging"
    assert 0x1300000 < nor.Z_ENTRY < nor.Z_ENTRY + len(payload) + 4 * nor.MIB <= 0x20000000
    wrapped = nor.legacy(payload, 2, 0, nor.Z_ENTRY, b"Revival TS419P+ first boot")
    margin = 2 * nor.MIB - len(wrapped)
    assert margin >= 0
    args.output.mkdir(mode=0o700)
    image = args.output / "revival-firstboot.uImage"
    image.write_bytes(wrapped)
    for source, dest in ((config, "kirkwood.config"), (args.dtb, "kirkwood.dtb"),
                         (archive, "initramfs.cpio.gz"), (inventory, "initramfs.tsv")):
        shutil.copyfile(source, args.output / dest)
    files = (item for item in sorted(args.output.iterdir()) if item.is_file())
    (args.output / "SHA256SUMS").write_text("".join(
        f"{sha256(item.read_bytes()).hexdigest()}  {item.name}\n" for item in files
        if item.name != "SHA256SUMS"))
    print(f"PASS config/DTB/initramfs: ARMv5TE Kirkwood, two GE PHYs, absent storage, forced internal archive")
    print(f"PASS XZ decompression, exact linked cpio; resident DRAM [0x8000,{0x8000+resident:#x})")
    print(f"uImage {len(wrapped)} bytes (zImage {len(zimage)}, DTB {len(dtb)}, wrapper 64), margin {margin}")
    print(f"SHA-256 {sha256(wrapped).hexdigest()}")


if __name__ == "__main__":
    os.umask(0o077)
    main()
