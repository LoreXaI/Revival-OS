"""Experimental, interactive, zero-filled USB lab media only. No elevation."""

import argparse
import hashlib
import json
import mmap
import os
import platform
import re
import shutil
import stat
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import BinaryIO

from .images import StorageError, _regular, _stream, simulate, verify
from .inventory import Disk, inventory

# Linux x86-64 UAPI linux/fs.h
_BLKGETDISKSEQ = 0x80081280
_BLKGETSIZE64 = 0x80081272
_BLKSSZGET = 0x1268
_BLOCK = 1024 * 1024


def _select(serial: str, size: int) -> Disk:
    matches = [disk for disk in inventory() if disk.serial == serial]
    if len(matches) != 1 or not re.fullmatch(r"[a-zA-Z0-9._-]{1,128}", serial):
        raise StorageError("Missing or ambiguous USB serial")
    disk = matches[0]
    if (disk.blockers != ("PHYSICAL_IO_UNQUALIFIED",) or disk.bus != "USB"
            or disk.mounts or disk.partitions or disk.size != size or disk.sector_size != 512
            or not re.fullmatch(r"/dev/sd[a-z]+", disk.path)):
        raise StorageError("Requires a dedicated unmounted, unpartitioned USB of exact image size")
    return disk


def _identity(fd: int, disk: Disk) -> int:
    import fcntl

    def query(command: int, n: int) -> int:
        return int.from_bytes(fcntl.ioctl(fd, command, bytes(n)), "little")

    opened = os.fstat(fd)
    if not stat.S_ISBLK(opened.st_mode) or opened.st_rdev != os.lstat(disk.path).st_rdev:
        raise StorageError("USB identity mismatch")
    node = Path("/sys/class/block") / Path(disk.path).name
    major_minor = f"{os.major(opened.st_rdev)}:{os.minor(opened.st_rdev)}"
    sequence = query(_BLKGETDISKSEQ, 8)
    if (not sequence or (node / "dev").read_text().strip() != major_minor
            or int((node / "diskseq").read_text()) != sequence
            or not any(re.fullmatch("usb[0-9]+", part) for part in node.resolve(strict=True).parts)
            or any((node / "holders").iterdir()) or any(node.glob("*/partition"))
            or query(_BLKGETSIZE64, 8) != disk.size or query(_BLKSSZGET, 4) != 512
            or _select(disk.serial, disk.size) != disk):
        raise StorageError("USB changed or busy")
    return sequence


def _transfer(fd: int, size: int, *, source: BinaryIO | None = None,
              blank_capture: BinaryIO | None = None) -> str:
    """Direct I/O needs aligned buffers. Never continue a short transfer."""
    digest = hashlib.sha256()
    with mmap.mmap(-1, _BLOCK) as buffer:
        for offset in range(0, size, _BLOCK):
            length = min(_BLOCK, size - offset)
            with memoryview(buffer)[:length] as block:
                if source is not None:
                    if source.readinto(block) != length or os.pwrite(fd, block, offset) != length:
                        raise StorageError("Short transfer")
                elif os.preadv(fd, [block], offset) != length:
                    raise StorageError("Short device read")
                if blank_capture is not None:
                    if buffer[:length].count(0) != length:
                        raise StorageError("USB contains data, refusing to write")
                    if blank_capture.write(block) != length:
                        raise StorageError("Short backup")
                digest.update(block)
    return digest.hexdigest()


def _backup(fd: int, size: int, output: Path) -> str:
    if os.path.lexists(output) or shutil.disk_usage(output.parent).free < size:
        raise StorageError("Need a new backup path and enough free space")
    with TemporaryDirectory(dir=output.parent) as temp:
        staged = Path(temp) / "backup"
        with staged.open("xb") as target:
            staged.chmod(0o600)
            digest = _transfer(fd, size, blank_capture=target)
            target.flush()
            os.fsync(target.fileno())
        if verify(staged, digest) != size:
            raise StorageError("Backup size mismatch")
        os.link(staged, output)
        directory = os.open(output.parent, os.O_DIRECTORY | os.O_RDONLY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    return digest


def _run(fd: int, disk: Disk, image: Path, expected: str, backup: Path) -> dict:
    sequence = _identity(fd, disk)
    original = _backup(fd, disk.size, backup)
    print(f"LAB ONLY. Overwrite ALL {disk.size} bytes on {disk.path} {disk.model!a}.")
    print(f"Image SHA-256 {expected}\nVerified blank backup SHA-256 {original}")
    phrase = f"ERASE {disk.serial} {sequence}"
    if input(f"Type {phrase!a} to continue > ") != phrase:
        raise StorageError("Consent declined")
    if verify(backup, original) != disk.size:
        raise StorageError("Preflight failed")
    writing = False
    try:
        with _regular(image) as source:
            if _stream(source) != expected or source.tell() != disk.size:
                raise StorageError("Image preflight failed")
            source.seek(0)
            if _transfer(fd, disk.size) != original or _identity(fd, disk) != sequence:
                raise StorageError("USB changed since backup")
            writing = True
            if _transfer(fd, disk.size, source=source) != expected:
                raise StorageError("Image changed")
        os.fsync(fd)
        if _transfer(fd, disk.size) != expected or _identity(fd, disk) != sequence:
            raise StorageError("Readback mismatch")
    except BaseException as error:
        if not writing:
            raise
        raise StorageError("RECOVERY_REQUIRED. Do not retry. Inspect media independently.") from error
    return {"scope": "linux-usb-lab", "diskseq": sequence, "bytes": disk.size,
            "backup_sha256": original, "readback_sha256": expected}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("assembly", type=Path)
    parser.add_argument("--backup", required=True, type=Path)
    parser.add_argument("--serial", required=True)
    parser.add_argument("--sha256", required=True)
    args = parser.parse_args()
    if (sys.platform != "linux" or platform.machine() != "x86_64" or os.geteuid() == 0
            or not sys.stdin.isatty() or not sys.stdout.isatty()):
        parser.error("Requires interactive, unprivileged x86-64 Linux")
    try:
        with TemporaryDirectory(dir=args.backup.parent) as temp:
            image = Path(temp) / "verified.img"
            staged = simulate(args.assembly, image, args.sha256)
            disk = _select(args.serial, staged.size)
            fd = os.open(disk.path, os.O_RDWR | os.O_EXCL | os.O_NOFOLLOW | os.O_DIRECT)
            try:
                result = _run(fd, disk, image, staged.sha256, args.backup)
            finally:
                os.close(fd)
            print(json.dumps(result))
    except (OSError, EOFError, StorageError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
