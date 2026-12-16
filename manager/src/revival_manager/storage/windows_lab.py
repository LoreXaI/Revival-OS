"""Interactive Windows lab writer for dedicated, zero-filled removable USB media."""

import argparse
import hashlib
import json
import mmap
import os
import platform
import re
import secrets
import shutil
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from ._win32 import NativeDisk
from .images import StorageError, _local, _regular, _stream, simulate, verify
from .inventory import _disk, _snapshot

_BLOCK = 1 << 20


def _select(serial: str, capacity: int):
    if not re.fullmatch(r"[a-zA-Z0-9._-]{1,128}", serial):
        raise StorageError("Invalid USB serial")
    matches = [
        row
        for row in _snapshot()
        if (row.get("serial") or "").strip().casefold() == serial.casefold()
    ]
    if len(matches) != 1:
        raise StorageError("Expected one USB with the selected serial")
    row = matches[0]
    disk = _disk(row)
    number = row.get("number")
    if (
        type(number) is not int
        or number <= 0
        or not (row.get("uid") or "").strip()
        or row.get("available") is not True
        or row.get("raw") is not True
        or disk.blockers != ("PHYSICAL_IO_UNQUALIFIED",)
        or disk.serial != serial
        or disk.size != capacity
    ):
        raise StorageError(
            "Requires a healthy, empty, unmounted USB of exact image size"
        )
    return disk, number, row["uid"]


def _identity(device: NativeDisk, selected):
    disk, number, _ = selected
    identity = device.identity()
    if (
        identity.number != number
        or identity.flags & 3
        or not any(identity.guid)
        or identity.bus != 7
        or not identity.removable
        or identity.serial != disk.serial
        or identity.sector != 512
        or identity.capacity != disk.size
    ):
        raise StorageError("Native USB identity mismatch")
    return identity, device.change_count()


def _transfer(device, size, *, source=None, blank_capture=None):
    """Use a page-aligned buffer for synchronous, unbuffered Win32 transfers."""
    digest = hashlib.sha256()
    with mmap.mmap(-1, _BLOCK) as buffer:
        for offset in range(0, size, _BLOCK):
            length = min(_BLOCK, size - offset)
            with memoryview(buffer)[:length] as block:
                if source is not None and source.readinto(block) != length:
                    raise StorageError("Short image read")
                device.transfer(offset, block, write=source is not None)
                if blank_capture is not None:
                    if buffer[:length].count(0) != length:
                        raise StorageError("USB contains data, refusing to write")
                    if blank_capture.write(block) != length:
                        raise StorageError("Short backup")
                digest.update(block)
    return digest.hexdigest()


def _backup(device, size: int, output: Path) -> str:
    if os.path.lexists(output) or shutil.disk_usage(output.parent).free < size:
        raise StorageError("Need a new backup path and enough free space")
    with TemporaryDirectory(dir=output.parent) as temp:
        staged = Path(temp) / "backup"
        with staged.open("xb") as target:
            digest = _transfer(device, size, blank_capture=target)
            target.flush()
            os.fsync(target.fileno())
        if verify(staged, digest) != size:
            raise StorageError("Backup size mismatch")
        os.link(staged, output)
    return digest


def _run(device, selected, image: Path, expected: str, backup: Path) -> dict:
    disk, number, _ = selected
    identity = _identity(device, selected)
    original = _backup(device, disk.size, backup)
    print(f"LAB ONLY. Overwrite ALL {disk.size} bytes on disk {number} {disk.model!a}.")
    print(f"Image SHA-256 {expected}\nVerified blank backup SHA-256 {original}")
    phrase = f"ERASE {disk.serial} {secrets.token_hex(4)}"
    if input(f"Type {phrase!a} to continue > ") != phrase:
        raise StorageError("Consent declined")
    if verify(backup, original) != disk.size:
        raise StorageError("Backup changed")
    writing = False
    try:
        with _regular(image) as source:
            if _stream(source) != expected or source.tell() != disk.size:
                raise StorageError("Image preflight failed")
            source.seek(0)
            if (
                _transfer(device, disk.size) != original
                or _select(disk.serial, disk.size) != selected
                or _identity(device, selected) != identity
            ):
                raise StorageError("USB changed since backup")
            writing = True
            if _transfer(device, disk.size, source=source) != expected:
                raise StorageError("Image changed during write")
        device.flush()
        if (
            _transfer(device, disk.size) != expected
            or _identity(device, selected) != identity
        ):
            raise StorageError("USB readback failed")
    except BaseException as error:
        if not writing:
            raise
        raise StorageError(
            "RECOVERY_REQUIRED. Do not retry. Inspect media independently."
        ) from error
    return {
        "scope": "windows-usb-lab",
        "bytes": disk.size,
        "backup_sha256": original,
        "readback_sha256": expected,
    }


def _stage(assembly: Path, output: Path, expected: str):
    """Only a full standard preparation is eligible. The kit owns GPT checks."""
    with _regular(assembly.parent / "report.json") as stream:
        if os.fstat(stream.fileno()).st_size > 1 << 20:
            raise StorageError("Oversized kit report")
        report = json.load(stream)
    if (
        not isinstance(report, dict)
        or report.get("contract") != 1
        or report.get("profile") != "ts419pplus"
        or report.get("mode") != "standard"
        or report.get("scope") != "offline-assembly"
        or not isinstance(report.get("outputs"), dict)
        or report["outputs"].get("usb/usb.img") != expected
    ):
        raise StorageError("Requires a standard Manager USB assembly")
    verify(assembly / "assembly.json", report["outputs"].get("usb/assembly.json"))
    return simulate(assembly, output, expected)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("assembly", type=Path)
    parser.add_argument("--backup", required=True, type=Path)
    parser.add_argument("--serial", required=True)
    parser.add_argument("--sha256", required=True)
    args = parser.parse_args()
    if (
        sys.platform != "win32"
        or platform.machine().lower() not in ("amd64", "x86_64")
        or not sys.stdin.isatty()
        or not sys.stdout.isatty()
    ):
        parser.error("Requires interactive x86-64 Windows")
    try:
        _local(args.backup)
        with TemporaryDirectory(dir=args.backup.parent) as temp:
            image = Path(temp) / "verified.img"
            staged = _stage(args.assembly, image, args.sha256)
            selected = _select(args.serial, staged.size)
            with NativeDisk(selected[1]) as device:
                report = _run(device, selected, image, staged.sha256, args.backup)
            print(json.dumps(report))
    except (OSError, EOFError, ValueError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
