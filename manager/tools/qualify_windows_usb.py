"""Hosted Windows runner only. Exercise direct I/O on a new file-backed VHDX."""

import ctypes as c
import hashlib
import json
import os
import re
import struct
import subprocess
import sys
import tempfile
import uuid
from contextlib import contextmanager
from pathlib import Path

from revival_manager.storage import StorageError
from revival_manager.storage._win32 import NativeDisk
from revival_manager.storage.windows_lab import _backup, _transfer

SIZE = 64 << 20
_QUERY = r"""
$ErrorActionPreference = 'Stop'
$items = @(Get-Disk -Number ([int]$env:REVIVAL_TEST_NUMBER))
if ($items.Count -ne 1) {throw 'Expected one temporary virtual disk'}
$d = $items[0]
[Console]::Error.WriteLine("VHDX bus=$($d.BusType) style=$($d.PartitionStyle) size=$($d.Size) partitions=$($d.NumberOfPartitions)")
if (($d.CimInstanceProperties['BusType'].Value -ne 15) -or ($d.IsSystem -ne $false) -or
    ($d.IsBoot -ne $false) -or ($d.NumberOfPartitions -ne 0) -or
    ($d.PartitionStyle -ne 'RAW') -or ($d.Size -ne 64MB)) {throw 'Unexpected disk'}
$d.Number
"""


@contextmanager
def _pinned_image(path):
    """Ask the virtual disk service for the device object backing this exact file."""
    api = c.WinDLL("virtdisk")
    api.OpenVirtualDisk.argtypes = [
        c.c_void_p,
        c.c_wchar_p,
        c.c_uint32,
        c.c_uint32,
        c.c_void_p,
        c.POINTER(c.c_void_p),
    ]
    api.GetVirtualDiskPhysicalPath.argtypes = [
        c.c_void_p,
        c.POINTER(c.c_uint32),
        c.c_wchar_p,
    ]
    # VIRTUAL_STORAGE_TYPE_DEVICE_VHDX, VIRTUAL_STORAGE_TYPE_VENDOR_MICROSOFT
    store = (
        struct.pack("<I", 3)
        + uuid.UUID("ec984aec-a0f9-47e9-901f-71415a66345b").bytes_le
    )
    handle = c.c_void_p()
    status = api.OpenVirtualDisk(store, str(path), 0x80000, 0, None, c.byref(handle))
    if status:
        raise c.WinError(status)
    try:
        yield api, handle
    finally:
        if not c.WinDLL("kernel32").CloseHandle(handle):
            raise StorageError("Virtual disk handle close failed")


def _number(binding):
    api, handle = binding
    device = c.create_unicode_buffer(512)
    length = c.c_uint32(c.sizeof(device))
    status = api.GetVirtualDiskPhysicalPath(handle, c.byref(length), device)
    if status:
        raise c.WinError(status)
    match = re.fullmatch(
        re.escape(r"\\.\PhysicalDrive") + r"([1-9][0-9]*)",
        device.value,
        re.IGNORECASE,
    )
    if not match:
        raise StorageError("No matching virtual disk device")
    number = int(match[1])
    script = (
        Path(os.environ["SystemRoot"])
        / "System32/WindowsPowerShell/v1.0/powershell.exe"
    )
    observed = int(
        subprocess.check_output(
            [script, "-NoProfile", "-NonInteractive", "-Command", _QUERY],
            env={**os.environ, "REVIVAL_TEST_NUMBER": str(number)},
            timeout=45,
        )
    )
    if observed != number:
        raise StorageError("VHDX mapping changed")
    return number


def _exercise(path, binding):
    number = _number(binding)
    image = path.with_suffix(".img")
    # Keep both ends blank so no filesystem or partition table can be discovered.
    with image.open("xb") as target:
        target.seek(8 << 20)
        target.write(os.urandom(2 << 20))
        target.truncate(SIZE)
    with image.open("rb") as source:
        expected = hashlib.file_digest(source, "sha256").hexdigest()
    # Keep one Virtual Disk API metadata handle pinned across all rechecks.
    # Verify the same device GUID on every exclusive physical handle.
    with NativeDisk(number) as probe:
        initial = probe.identity()
    if not any(initial.guid) or _number(binding) != number:
        raise StorageError("VHDX mapping changed before write")
    with NativeDisk(number) as device:
        observed = device.identity()
        if (
            observed.bus != 15
            or observed.number != number
            or observed.capacity != SIZE
            or observed.sector != 512
            or observed != initial
        ):
            raise StorageError("Only the new file-backed virtual disk is permitted")
        original = _backup(device, SIZE, path.with_suffix(".backup"))
        with image.open("rb") as source:
            if (
                device.identity() != observed
                or _transfer(device, SIZE, source=source) != expected
            ):
                raise StorageError("VHDX write failed")
        device.flush()
        if _transfer(device, SIZE) != expected or device.identity() != observed:
            raise StorageError("VHDX readback failed")
    if _number(binding) != number:
        raise StorageError("VHDX mapping changed after readback")
    with NativeDisk(number) as check:
        if check.identity() != observed or _transfer(check, SIZE) != expected:
            raise StorageError("VHDX verification after reopen failed")
    print(
        json.dumps(
            {
                "scope": "windows-vhdx-only",
                "size": SIZE,
                "original_sha256": original,
                "readback_sha256": expected,
            }
        )
    )


def main():
    if (
        sys.platform != "win32"
        or os.environ.get("GITHUB_ACTIONS") != "true"
        or os.environ.get("RUNNER_ENVIRONMENT") != "github-hosted"
    ):
        raise SystemExit("Only supported on GitHub-hosted Windows CI")
    with tempfile.TemporaryDirectory(dir=os.environ["RUNNER_TEMP"]) as folder:
        path = (Path(folder) / "blank.vhdx").absolute()
        if (
            not str(path).isascii()
            or path.exists()
            or any(ch in str(path) for ch in '"\r\n')
        ):
            raise StorageError("Unexpected temporary path")
        program = Path(os.environ["SystemRoot"]) / "System32/diskpart.exe"

        def diskpart(*commands):
            script = path.with_suffix(".txt")
            script.write_text("\n".join(commands) + "\n", encoding="ascii")
            subprocess.run([program, "/s", script], check=True, timeout=90)

        select = f'select vdisk file="{path}"'
        try:
            diskpart(
                f'create vdisk file="{path}" maximum=64 type=expandable',
                select,
                "attach vdisk",
            )
            with _pinned_image(path) as binding:
                _exercise(path, binding)
        finally:
            if path.exists():
                diskpart(select, "detach vdisk")


if __name__ == "__main__":
    main()
