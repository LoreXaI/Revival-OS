"""Read-only host inventory. Nothing here opens, unmounts or ejects media."""

import json
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from .images import StorageError


@dataclass(frozen=True)
class Disk:
    path: str
    model: str
    serial: str
    size: int
    sector_size: int
    bus: str
    mounts: tuple[str, ...]
    partitions: tuple[str, ...]
    blockers: tuple[str, ...]


_LINUX = [
    "/usr/bin/lsblk", "--json", "--tree", "--bytes", "--output",
    "NAME,PATH,TYPE,MODEL,SERIAL,SIZE,LOG-SEC,TRAN,RO,MOUNTPOINTS",
]

# Fixed query, no disk names or user-supplied values interpolated into script.
_WINDOWS = r"""
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$items = @(Get-Disk | ForEach-Object {
    $parts = @()
    if ($_.NumberOfPartitions -gt 0) {
        $parts = @(Get-Partition -DiskNumber $_.Number)
    }
    @{
        number = $_.Number
        uid = $_.UniqueId
        raw = ($_.PartitionStyle -eq 'RAW' -and $_.NumberOfPartitions -eq 0)
        available = ($_.IsSystem -eq $false -and $_.IsBoot -eq $false -and
                     $_.IsClustered -eq $false -and $_.IsOffline -eq $false -and
                     $_.IsReadOnly -eq $false -and $_.HealthStatus -eq 'Healthy' -and
                     $_.OperationalStatus -contains 'Online')
        path = $_.Path
        model = $_.FriendlyName
        serial = $_.SerialNumber
        size = $_.Size
        'log-sec' = $_.LogicalSectorSize
        tran = [string]$_.BusType
        ro = $_.IsReadOnly
        system = ($_.IsSystem -or $_.IsBoot)
        offline = $_.IsOffline
        mountpoints = @($parts | ForEach-Object { $_.AccessPaths })
        partitions = @($parts | ForEach-Object { [string]$_.PartitionNumber })
    }
})
ConvertTo-Json -InputObject $items -Compress -Depth 4
"""


def _descendants(node: dict):
    yield node
    for child in node.get("children", []):
        yield from _descendants(child)


def _disk(row: dict) -> Disk:
    nodes = list(_descendants(row))
    mounts = tuple(path for node in nodes for path in node["mountpoints"] if path)
    partitions = tuple(row["partitions"]) if "partitions" in row else tuple(
        child["path"] for child in nodes[1:] if child["type"] == "part"
    )
    bus = (row["tran"] or "").strip().upper()
    model, serial = ((row[key] or "").strip() for key in ("model", "serial"))
    size, sector = int(row["size"]), int(row["log-sec"])
    reasons = ["PHYSICAL_IO_UNQUALIFIED"]
    if row.get("system") or set(mounts) & {"/", "/boot", "/boot/efi", "[SWAP]"}:
        reasons.append("SYSTEM_DISK")
    if bus != "USB":
        reasons.append("NOT_USB")
    if not (row["path"] and model and serial):
        reasons.append("INCOMPLETE_IDENTITY")
    if size <= 0 or sector != 512 or size % sector:
        reasons.append("INCOMPATIBLE_GEOMETRY")
    if any(node.get("ro") not in (False, 0, "0") for node in nodes):
        reasons.append("READ_ONLY")
    if row.get("offline") or mounts or any(node["type"] != "part" for node in nodes[1:]):
        reasons.append("BUSY_OR_OFFLINE")
    if partitions:
        reasons.append("EXISTING_PARTITIONS")
    return Disk(row["path"] or "", model, serial, size, sector, bus, mounts, partitions, tuple(reasons))


def _snapshot() -> list[dict]:
    """Collect a fresh snapshot. Never use a previous inventory as write authorization."""
    windows = sys.platform == "win32"
    if windows:
        shell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
        argv = [str(shell), "-NoProfile", "-NonInteractive", "-Command", _WINDOWS]
    elif sys.platform == "linux":
        argv = _LINUX
    else:
        raise StorageError("Host inventory unavailable")
    try:
        result = subprocess.run(argv, capture_output=True, check=True, timeout=20)
        report = json.loads(result.stdout)
        if windows:
            if not isinstance(report, list) or not all(isinstance(row, dict) for row in report):
                raise StorageError("Invalid host inventory")
            return report
        return [row for row in report["blockdevices"] if row["type"] == "disk"]
    except (OSError, subprocess.SubprocessError, KeyError, TypeError, ValueError,
            AttributeError, RecursionError) as error:
        raise StorageError("Cannot obtain a complete disk inventory") from error


def inventory() -> list[Disk]:
    try:
        return [_disk(row) for row in _snapshot()]
    except (KeyError, TypeError, ValueError, AttributeError, RecursionError) as error:
        raise StorageError("Cannot obtain a complete disk inventory") from error


def inspect(selected: Disk, image_bytes: int) -> Disk:
    """Re-check identity, mounts and exact geometry for a dry run. No raw I/O."""
    matches = [disk for disk in inventory() if disk.path == selected.path]
    if matches != [selected]:
        raise StorageError("Disk selection expired")
    if selected.size != image_bytes:
        raise StorageError("Exact media capacity required")
    return matches[0]
