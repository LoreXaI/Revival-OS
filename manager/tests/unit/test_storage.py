"""All host command responses are synthetic. No probe or access to a physical disk."""

import hashlib
import importlib
import json
import os
import subprocess
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from revival_manager import storage
from revival_manager.storage import StorageError, capture, inspect, inventory, simulate, verify

probe = importlib.import_module("revival_manager.storage.inventory")


@pytest.fixture
def image(tmp_path):
    path = tmp_path / "usb.img"
    path.write_bytes(b"fixture" * 200_000)
    return path


def test_private_capture_and_independent_readback(tmp_path, image):
    output = tmp_path / "copia con spazi è.img"
    result = capture(image, output)
    assert result.sha256 == hashlib.sha256(image.read_bytes()).hexdigest()
    assert verify(output, result.sha256) == result.size == image.stat().st_size
    if os.name == "posix":
        assert output.stat().st_mode & 0o077 == 0
    with pytest.raises(StorageError, match="already exists"):
        capture(image, output)
    output.write_bytes(b"altered")
    with pytest.raises(StorageError, match="digest mismatch"):
        verify(output, result.sha256)


def test_simulate_requires_matching_assembly(tmp_path, image):
    output = tmp_path / "new.img"
    digest = hashlib.sha256(image.read_bytes()).hexdigest()
    record = {
        "format": 1, "platform": "qnap-ts419p-plus-armv5",
        "sha256": {"usb.img": digest},
        "layout": {"bytes": image.stat().st_size, "p1": {}, "p2": {}},
    }
    witness = tmp_path / "assembly.json"
    witness.write_text(json.dumps(record))
    with pytest.raises(StorageError):
        simulate(tmp_path, output, "0" * 64)
    assert not output.exists()
    assert simulate(tmp_path, output, digest).sha256 == digest
    image.write_bytes(b"changed")
    with pytest.raises(StorageError, match="size"):
        simulate(tmp_path, tmp_path / "other", digest)
    image.write_bytes(b"changed" * 200_000)
    with pytest.raises(StorageError, match="digest"):
        simulate(tmp_path, tmp_path / "other", digest)
    for malformed in (b"{}", b"null", b"{", b"[]"):
        witness.write_bytes(malformed)
        with pytest.raises(StorageError):
            simulate(tmp_path, tmp_path / "other", digest)
    assert not (tmp_path / "other").exists()


@pytest.mark.skipif(os.name != "posix", reason="POSIX special files")
def test_special_files_and_link_rejected(tmp_path, image):
    pipe = tmp_path / "fifo"
    os.mkfifo(pipe)
    link = tmp_path / "link"
    link.symlink_to(image)
    for unsafe in (pipe, link, tmp_path):
        with pytest.raises(StorageError, match="regular file"):
            capture(unsafe, tmp_path / "out")


def test_no_overwrite_when_racing(tmp_path, image, monkeypatch):
    destination = tmp_path / "target"
    original_link = os.link

    def race(staged, output):
        output.write_bytes(b"other writer")
        original_link(staged, output)

    monkeypatch.setattr(os, "link", race)
    with pytest.raises(FileExistsError):
        capture(image, destination)
    assert destination.read_bytes() == b"other writer"


def test_interrupted_or_corrupt_copy_never_published(tmp_path, image, monkeypatch):
    destination = tmp_path / "backup"
    with patch("shutil.disk_usage", return_value=SimpleNamespace(free=0)):
        with pytest.raises(StorageError, match="Insufficient"):
            capture(image, destination)
    for failure in (OSError("I/O"), InterruptedError(), KeyboardInterrupt()):
        with patch("os.fsync", side_effect=failure):
            with pytest.raises(type(failure)):
                capture(image, destination)
        assert not destination.exists()

    def corrupt(staged, digest):
        staged.write_bytes(b"corruption")
        return verify(staged, digest)

    monkeypatch.setattr(storage.images, "verify", corrupt)
    with pytest.raises(StorageError, match="digest"):
        capture(image, destination)
    assert list(tmp_path.iterdir()) == [image]


def _snapshot(monkeypatch, windows=False):
    row = {
        "path": "/dev/sdx", "type": "disk", "serial": "A", "model": "Test",
        "size": 512 * 100, "log-sec": 512, "tran": "usb", "ro": False,
        "mountpoints": [None],
    }
    monkeypatch.setenv("SystemRoot", "C:\\Windows")
    monkeypatch.setattr(probe, "sys", SimpleNamespace(platform="win32" if windows else "linux"))

    def synthetic(argv, *, capture_output, check, timeout):
        assert capture_output and check and timeout
        if windows:
            assert "-NoProfile" in argv and "Get-Disk" in argv[-1]
            response = [row]
        else:
            assert "--tree" in argv and "--json" in argv
            response = {"blockdevices": [row]}
        return SimpleNamespace(stdout=json.dumps(response))

    monkeypatch.setattr(subprocess, "run", synthetic)
    return row


def test_block_linux_nested_system_disk_and_busy_mount(monkeypatch):
    row = _snapshot(monkeypatch)
    row["children"] = [{
        "path": "/dev/sdx1", "type": "part", "ro": False, "mountpoints": [None],
        "children": [{"type": "crypt", "ro": False, "mountpoints": ["/", "/boot"]}],
    }]
    disk, = inventory()
    assert disk.mounts == ("/", "/boot")
    assert disk.partitions == ("/dev/sdx1",)
    assert {"SYSTEM_DISK", "BUSY_OR_OFFLINE", "EXISTING_PARTITIONS"} <= set(disk.blockers)


def test_windows_native_query(monkeypatch):
    row = _snapshot(monkeypatch, windows=True)
    row.update(system=True, tran="SATA", partitions=["1"], ro=True, serial=None)
    disk, = inventory()
    assert {"SYSTEM_DISK", "NOT_USB", "INCOMPLETE_IDENTITY", "READ_ONLY"} <= set(disk.blockers)


@pytest.mark.parametrize("change", [{"serial": "B"}, {"mountpoints": ["/mnt"]},
                                    {"log-sec": 4096}, {"path": "/dev/sdy"}])
def test_hotplug_and_geometry_invalidate_selection(monkeypatch, change):
    row = _snapshot(monkeypatch)
    disk, = inventory()
    assert inspect(disk, disk.size).blockers == ("PHYSICAL_IO_UNQUALIFIED",)
    with pytest.raises(StorageError, match="capacity"):
        inspect(disk, disk.size + 512)
    row.update(change)
    with pytest.raises(StorageError, match="expired"):
        inspect(disk, disk.size)


def test_enumeration_timeout():
    with patch("subprocess.run", side_effect=subprocess.TimeoutExpired("probe", 1)):
        with pytest.raises(StorageError, match="inventory"):
            inventory()
