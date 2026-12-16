"""Hosted Windows runner only. Exercise direct I/O on a new file-backed VHDX."""

import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from revival_manager.storage import StorageError
from revival_manager.storage._win32 import NativeDisk
from revival_manager.storage.windows_lab import _backup, _transfer

SIZE = 64 << 20
_QUERY = r"""
$ErrorActionPreference = 'Stop'
$items = @(Get-DiskImage -ImagePath $env:REVIVAL_TEST_VHD | Get-Disk)
if ($items.Count -ne 1) {throw 'Expected one temporary virtual disk'}
$d = $items[0]
if (($d.BusType -ne 'File Backed Virtual') -or ($d.IsSystem -ne $false) -or
    ($d.IsBoot -ne $false) -or ($d.NumberOfPartitions -ne 0) -or
    ($d.PartitionStyle -ne 'RAW') -or ($d.Size -ne 64MB)) {throw 'Unexpected disk'}
$d.Number
"""


def _number(path):
    script = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    return int(subprocess.check_output(
        [script, "-NoProfile", "-NonInteractive", "-Command", _QUERY],
        env={**os.environ, "REVIVAL_TEST_VHD": str(path)}, timeout=45,
    ))


def _exercise(path):
    number = _number(path)
    image = path.with_suffix(".img")
    # Keep both ends blank so no filesystem or partition table can be discovered.
    with image.open("xb") as target:
        target.seek(8 << 20)
        target.write(os.urandom(2 << 20))
        target.truncate(SIZE)
    with image.open("rb") as source:
        expected = hashlib.file_digest(source, "sha256").hexdigest()
    with NativeDisk(number) as device:
        observed = device.identity()
        if (observed.bus != 15 or observed.number != number or observed.capacity != SIZE
                or observed.sector != 512 or _number(path) != number):
            raise StorageError("Only the new file-backed virtual disk is permitted")
        original = _backup(device, SIZE, path.with_suffix(".backup"))
        with image.open("rb") as source:
            if device.identity() != observed or _transfer(device, SIZE, source=source) != expected:
                raise StorageError("VHDX write failed")
        device.flush()
        if _transfer(device, SIZE) != expected or device.identity() != observed:
            raise StorageError("VHDX readback failed")
    print(json.dumps({"scope": "windows-vhdx-only", "size": SIZE,
                      "original_sha256": original, "readback_sha256": expected}))


def main():
    if (sys.platform != "win32" or os.environ.get("GITHUB_ACTIONS") != "true"
            or os.environ.get("RUNNER_ENVIRONMENT") != "github-hosted"):
        raise SystemExit("Only supported on GitHub-hosted Windows CI")
    with tempfile.TemporaryDirectory(dir=os.environ["RUNNER_TEMP"]) as folder:
        path = (Path(folder) / "blank.vhdx").absolute()
        if not str(path).isascii() or path.exists() or any(ch in str(path) for ch in '"\r\n'):
            raise StorageError("Unexpected temporary path")
        program = Path(os.environ["SystemRoot"]) / "System32/diskpart.exe"

        def diskpart(*commands):
            script = path.with_suffix(".txt")
            script.write_text("\n".join(commands) + "\n", encoding="ascii")
            subprocess.run([program, "/s", script], check=True, timeout=90)

        select = f'select vdisk file="{path}"'
        try:
            diskpart(f'create vdisk file="{path}" maximum=64 type=expandable',
                     select, "attach vdisk")
            _exercise(path)
        finally:
            if path.exists():
                diskpart(select, "detach vdisk")


if __name__ == "__main__":
    main()
