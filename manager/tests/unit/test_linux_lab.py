"""Drive the lab protocol against private temporary files only."""

import hashlib
import sys
from unittest.mock import patch

import pytest

from revival_manager.storage import Disk, StorageError
from revival_manager.storage import linux_lab as lab


pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="Linux media protocol")
SIZE = 1024 * 1024 + 512
DISK = Disk("/dev/sdx", "Synthetic", "SERIAL", SIZE, 512, "USB", (), (), ("PHYSICAL_IO_UNQUALIFIED",))


@pytest.fixture
def fixture(tmp_path):
    source = tmp_path / "source.img"
    source.write_bytes(b"x" * SIZE)
    expected = hashlib.sha256(source.read_bytes()).hexdigest()
    device = tmp_path / "device.img"
    device.write_bytes(bytes(SIZE))
    with device.open("r+b", buffering=0) as stream:
        yield stream.fileno(), DISK, source, expected, tmp_path / "backup.img"


def test_lab_usb_rejects_regular_file_before_backup(fixture):
    with pytest.raises(StorageError, match="identity"):
        lab._run(*fixture)
    assert not fixture[-1].exists()


def test_selection_rejects_wrong_disk():
    with patch.object(lab, "inventory", return_value=[DISK]):
        with pytest.raises(StorageError):
            lab._select("OTHER", SIZE)
        with pytest.raises(StorageError):
            lab._select("SERIAL", SIZE + 512)
    with patch.object(lab, "inventory", return_value=[DISK, DISK]):
        with pytest.raises(StorageError):
            lab._select("SERIAL", SIZE)


def test_refuse_nonempty_target(fixture, tmp_path):
    device = tmp_path / "device.img"
    device.write_bytes(bytes(SIZE - 1) + b"x")
    with patch.object(lab, "_identity", return_value=123):
        with pytest.raises(StorageError, match="contains data"):
            lab._run(*fixture)
    assert device.read_bytes() == bytes(SIZE - 1) + b"x"
    assert not fixture[-1].exists()


@pytest.mark.parametrize("consent,sequence", [("", 123), ("ERASE SERIAL 123", 124)])
def test_aborted_before_first_write(fixture, tmp_path, consent, sequence):
    with patch.object(lab, "_identity", side_effect=[123, sequence]), patch("builtins.input", return_value=consent):
        with pytest.raises(StorageError):
            lab._run(*fixture)
    assert (tmp_path / "device.img").read_bytes() == fixture[-1].read_bytes() == bytes(SIZE)


@pytest.mark.parametrize("fault", ["short_write", "readback", "interrupt", None])
def test_file_protocol(fixture, tmp_path, monkeypatch, fault):
    monkeypatch.setattr(lab, "_identity", lambda *args: 123)
    monkeypatch.setattr("builtins.input", lambda prompt: "ERASE SERIAL 123")
    if fault == "short_write":
        monkeypatch.setattr(lab.os, "pwrite", lambda fd, data, offset: 0)
    if fault == "readback":
        monkeypatch.setattr(lab.os, "pwrite", lambda fd, data, offset: len(data))
    if fault == "interrupt":
        def interrupt(*args):
            raise KeyboardInterrupt
        monkeypatch.setattr(lab.os, "pwrite", interrupt)
    if fault:
        with pytest.raises(StorageError, match="RECOVERY_REQUIRED"):
            lab._run(*fixture)
    else:
        report = lab._run(*fixture)
        assert report["readback_sha256"] == fixture[3]
        assert (tmp_path / "device.img").read_bytes() == fixture[2].read_bytes()
    assert fixture[-1].read_bytes() == bytes(SIZE)
