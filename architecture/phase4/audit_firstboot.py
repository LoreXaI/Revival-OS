#!/usr/bin/env python3
"""Offline check of frozen RAM-only firstboot artifacts."""

import argparse
import gzip
import hashlib
import os
from pathlib import Path, PurePosixPath
import re
import stat
import subprocess

DISABLED = (
    "BLOCK", "NET", "INET", "MODULES", "MTD", "MTD_PARTITIONED_MASTER", "DEVMEM",
    "DEVKMEM", "DEVPORT", "PROC_KCORE", "WATCHDOG", "POWER_RESET", "POWER_RESET_QNAP",
    "USB_SUPPORT", "I2C", "I2C_CHARDEV", "SPI", "SPI_SPIDEV", "INPUT", "DMADEVICES",
    "GPIO_CDEV", "GPIO_SYSFS", "BLK_DEV_MD", "MD_AUTODETECT", "ATA", "SCSI",
)
FORBIDDEN_PROGRAMS = {
    "flashcp", "flash_erase", "flash_eraseall", "nandwrite", "devmem", "fw_setenv",
    "fw_printenv", "mdadm", "qcontrol", "dropbear", "sshd", "smbd", "udhcpc",
    "mdev", "insmod", "modprobe", "watchdog", "hwclock", "i2cset", "i2ctransfer",
    "flash_lock", "flash_unlock", "fbsplash", "mke2fs", "fdisk", "losetup",
}
KIRKWOOD_DISABLED_NODES = (
    "/gpio_keys",
    "/ocp@f1000000/serial@12100",
    "/ocp@f1000000/poweroff@12100",
    "/ocp@f1000000/i2c@11000",
    "/ocp@f1000000/spi@10600",
    "/ocp@f1000000/sata@80000",
    "/ocp@f1000000/ethernet-controller@72000",
    "/ocp@f1000000/ethernet-controller@76000",
)
SAFE_CHARACTER_DEVICES = {"dev/console": (5, 1), "dev/null": (1, 3)}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def verified_files(directory):
    files = set()
    for line in (directory / "SHA256SUMS").read_text().splitlines():
        match = re.fullmatch(r"([0-9a-f]{64}) [ *]([A-Za-z0-9_.-]+)", line)
        require(match is not None, f"invalid manifest entry: {line!r}")
        digest, name = match.groups()
        require(name not in {".", ".."} and name not in files, f"unsafe manifest name: {name}")
        path = directory / name
        require(path.is_file() and not path.is_symlink(), f"missing or non-regular file: {name}")
        with path.open("rb") as file:
            require(hashlib.file_digest(file, "sha256").hexdigest() == digest, f"hash mismatch: {name}")
        files.add(name)
    require(files, "manifest is empty")
    return files


def config_policy(config, kirkwood):
    settings = dict(re.findall(r"^CONFIG_([A-Z0-9_]+)=(.*)$", config.read_text(), re.M))
    for symbol in DISABLED:
        if symbol == "POWER_RESET" and not kirkwood and settings.get("POWER_RESET_VERSATILE") == "y":
            continue
        require(settings.get(symbol) not in {"m", "y"}, f"unsafe kernel option: {symbol}")
    for symbol in ("BLK_DEV_INITRD", "RD_GZIP", "PROC_FS", "SYSFS", "CMDLINE_FORCE"):
        require(settings.get(symbol) == "y", f"required kernel option missing: {symbol}")
    if kirkwood:
        for symbol in ("MACH_KIRKWOOD", "ARM_APPENDED_DTB", "ARM_ATAG_DTB_COMPAT"):
            require(settings.get(symbol) == "y", f"missing legacy boot support: {symbol}")
        require(settings.get("SERIAL_8250_NR_UARTS") == "1", "extra serial ports")
        require(settings.get("SERIAL_8250_RUNTIME_UARTS") == "1", "extra runtime serial ports")
        require(settings.get("CMDLINE") == '"console=ttyS0,115200n8 rdinit=/init"', "unexpected cmdline")


def archive_entries(path):
    with gzip.open(path, "rb") as stream:
        data = stream.read(16 * 1024 * 1024 + 1)
    require(len(data) <= 16 * 1024 * 1024, "unexpectedly large firstboot initramfs")
    offset = 0
    while offset < len(data):
        header = data[offset:offset + 110]
        require(len(header) == 110 and header[:6] in {b"070701", b"070702"}, "invalid cpio header")
        fields = [int(header[index:index + 8], 16) for index in range(6, 110, 8)]
        mode, size, major, minor, name_size = (fields[index] for index in (1, 6, 9, 10, 11))
        name_at = offset + 110
        name = data[name_at:name_at + name_size]
        require(name_size >= 2 and len(name) == name_size and name.endswith(b"\0"), "invalid cpio name")
        name = name[:-1].decode()
        payload_at = (name_at + name_size + 3) & ~3
        end_at = payload_at + size
        require(end_at <= len(data), "truncated cpio entry")
        offset = (end_at + 3) & ~3
        if name == "TRAILER!!!":
            require(not any(data[offset:]), "unexpected data after archive")
            return
        yield name, mode, (major, minor), data[payload_at:end_at]
    raise ValueError("missing cpio trailer")


def initramfs_policy(archive, expected_init):
    names = set()
    for name, mode, device, payload in archive_entries(archive):
        path = PurePosixPath(name)
        require(not path.is_absolute() and ".." not in path.parts, f"unsafe archive path: {name}")
        normalized = str(path)
        require(normalized not in names, f"duplicate path in initramfs: {normalized}")
        names.add(normalized)
        kind = stat.S_IFMT(mode)
        require(kind == stat.S_IFDIR or (path.name not in FORBIDDEN_PROGRAMS and not name.endswith(".ko")),
                f"forbidden payload: {name}")
        allowed_kind = kind in {stat.S_IFDIR, stat.S_IFREG, stat.S_IFLNK}
        require(allowed_kind or (kind == stat.S_IFCHR and SAFE_CHARACTER_DEVICES.get(normalized) == device),
                f"unexpected device or special node: {name}")
        if normalized == "bin/busybox":
            require(kind == stat.S_IFREG and payload.startswith(b"\x7fELF"), "missing BusyBox ELF")
        if normalized == "init":
            require(kind == stat.S_IFREG and mode & 0o100 and payload == expected_init.read_bytes(),
                    "init differs from reviewed source")
    require({"init", "bin/busybox", "dev/console"} <= names, "missing boot files")
    return len(names)


def dtb_policy(path):
    fdtget = os.environ.get("FDTGET", "fdtget")
    for node in KIRKWOOD_DISABLED_NODES:
        result = subprocess.check_output([fdtget, "-t", "s", path, node, "status"], text=True)
        require(result.strip() == "disabled", f"active device tree node: {node}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--kernel-config", required=True)
    parser.add_argument("--initramfs", default="rootfs.cpio.gz")
    parser.add_argument("--dtb", help="Kirkwood profile and compiled DTB to check")
    args = parser.parse_args()
    files = verified_files(args.directory)
    require({args.kernel_config, args.initramfs} <= files, "config or initramfs is not in manifest")
    config_policy(args.directory / args.kernel_config, bool(args.dtb))
    init = Path(__file__).resolve().parents[2] / "buildroot/board/firstboot/overlay/init"
    entries = initramfs_policy(args.directory / args.initramfs, init)
    if args.dtb:
        require(args.dtb in files, "DTB is not in manifest")
        dtb_policy(args.directory / args.dtb)
    print(f"PASS: {len(files)} manifest entries, {entries} initramfs entries, kernel policy and reviewed init")
    if args.dtb:
        print("PASS: Kirkwood device policy and forced UART0 command line")


if __name__ == "__main__":
    main()
