"""Fake media and Windows API responses only. Never enumerate or open a disk."""

import hashlib
import json
import struct
from dataclasses import replace

import pytest
from revival_manager.storage import StorageError
from revival_manager.storage import windows_lab as lab
from revival_manager.storage._win32 import Identity, _decode

SIZE = (1 << 20) + 512
SERIAL = "TEST-001"
DISK = {
    "number": 2,
    "uid": "synthetic",
    "path": "fixture",
    "serial": SERIAL,
    "model": "Test",
    "size": SIZE,
    "log-sec": 512,
    "tran": "usb",
    "ro": False,
    "system": False,
    "offline": False,
    "mountpoints": [],
    "partitions": [],
    "available": True,
    "raw": True,
}


class FakeDrive:
    def __init__(self):
        self.data = bytearray(SIZE)
        self.id = Identity(2, b"x" * 16, 0, 7, True, SERIAL, SIZE, 512)
        self.changes = 1
        self.writes = 0
        self.flushes = 0
        self.fault = ""

    def identity(self):
        return self.id

    def change_count(self):
        return self.changes

    def transfer(self, offset, block, *, write):
        if write:
            self.writes += 1
            if self.fault == "disconnect" and offset:
                raise OSError("Unplugged")
            self.data[offset : offset + len(block)] = block
        else:
            block[:] = self.data[offset : offset + len(block)]

    def flush(self):
        self.flushes += 1
        if self.fault == "flush":
            raise OSError("Flush failed")
        if self.fault == "corrupt":
            self.data[-1] ^= 1
        if self.fault == "media":
            self.changes += 1


@pytest.fixture
def job(tmp_path, monkeypatch):
    monkeypatch.setattr(lab, "_snapshot", lambda: [DISK.copy()])
    monkeypatch.setattr(lab.secrets, "token_hex", lambda _: "0123abcd")
    monkeypatch.setattr("builtins.input", lambda _: "ERASE TEST-001 0123abcd")
    image = tmp_path / "usb.img"
    image.write_bytes(b"X" * SIZE)
    return (
        FakeDrive(),
        lab._select(SERIAL, SIZE),
        image,
        hashlib.sha256(image.read_bytes()).hexdigest(),
        tmp_path / "backup",
    )


@pytest.mark.parametrize(
    "change",
    [
        {"system": True},
        {"offline": True},
        {"ro": True},
        {"available": False},
        {"number": 0},
        {"uid": ""},
        {"raw": False},
        {"serial": "OTHER"},
        {"size": SIZE + 512},
        {"log-sec": 4096},
        {"tran": "SATA"},
        {"partitions": ["1"]},
        {"mountpoints": ["C:"]},
    ],
)
def test_unfit_target(monkeypatch, change):
    monkeypatch.setattr(lab, "_snapshot", lambda: [DISK | change])
    with pytest.raises(StorageError):
        lab._select(SERIAL, SIZE)


def test_ambiguous(monkeypatch):
    monkeypatch.setattr(lab, "_snapshot", lambda: [DISK, DISK | {"number": 3}])
    with pytest.raises(StorageError):
        lab._select(SERIAL, SIZE)


@pytest.mark.parametrize(
    "change",
    [
        {"number": 4},
        {"guid": bytes(16)},
        {"flags": 1},
        {"flags": 2},
        {"bus": 15},
        {"removable": False},
        {"serial": "OTHER"},
        {"sector": 4096},
        {"capacity": SIZE + 512},
    ],
)
def test_wrong_handle(job, change):
    drive = job[0]
    drive.id = replace(drive.id, **change)
    with pytest.raises(StorageError):
        lab._run(*job)
    assert drive.writes == 0


@pytest.mark.parametrize(
    "problem", ["consent", "change", "uid", "backup", "image", "data"]
)
def test_expired_consent_and_nonempty(job, monkeypatch, problem):
    drive, _, image, _, backup = job
    if problem == "data":
        drive.data[-1] = 3
    elif problem == "consent":
        monkeypatch.setattr("builtins.input", lambda _: "YES")
    elif problem == "change":

        def consent(_):
            drive.changes += 1
            return "ERASE TEST-001 0123abcd"

        monkeypatch.setattr("builtins.input", consent)
    elif problem == "uid":
        monkeypatch.setattr(lab, "_snapshot", lambda: [DISK | {"uid": "other"}])
    elif problem == "backup":
        backup.write_bytes(b"keep")
    elif problem == "image":
        image.write_bytes(b"Y" * SIZE)
    with pytest.raises(StorageError):
        lab._run(*job)
    assert drive.writes == 0
    if problem == "backup":
        assert backup.read_bytes() == b"keep"


@pytest.mark.parametrize("problem", ["disconnect", "flush", "corrupt", "media"])
def test_failed_transfer_requires_recovery(job, problem):
    job[0].fault = problem
    with pytest.raises(StorageError, match="RECOVERY_REQUIRED"):
        lab._run(*job)
    assert job[-1].read_bytes() == bytes(SIZE)
    assert job[0].writes == 2


def test_verified_transfer(job):
    drive, _, image, expected, backup = job
    report = lab._run(*job)
    assert drive.data == image.read_bytes()
    assert drive.flushes == 1
    assert backup.read_bytes() == bytes(SIZE)
    assert report["readback_sha256"] == expected


def test_win32_records():
    device = struct.pack("<5I16sI", 40, 40, 0, 7, 2, b"x" * 16, 0)
    descriptor = (
        struct.pack("<IIBBBB6I", 40, 45, 0, 0, 1, 0, 0, 0, 0, 36, 7, 0)
        + SERIAL.encode()
        + b"\0"
    )
    geometry = bytes(20) + struct.pack("<IQ", 512, SIZE)
    assert _decode(device, descriptor, geometry) == FakeDrive().id
    for invalid in [
        descriptor[:-1],
        descriptor[:20],
        descriptor[:24] + bytes([255, 0, 0, 0]) + descriptor[28:],
    ]:
        with pytest.raises(StorageError):
            _decode(device, invalid, geometry)


def test_report_binding(tmp_path):
    assembly = tmp_path / "usb"
    assembly.mkdir()
    content = b"synthetic"
    digest = hashlib.sha256(content).hexdigest()
    (assembly / "usb.img").write_bytes(content)
    witness = json.dumps(
        {
            "format": 1,
            "platform": "qnap-ts419p-plus-armv5",
            "sha256": {"usb.img": digest},
            "layout": {"bytes": len(content), "p1": {}, "p2": {}},
        }
    ).encode()
    (assembly / "assembly.json").write_bytes(witness)
    report = {
        "mode": "standard",
        "contract": 1,
        "profile": "ts419pplus",
        "scope": "offline-assembly",
        "outputs": {
            "usb/usb.img": digest,
            "usb/assembly.json": hashlib.sha256(witness).hexdigest(),
        },
    }
    for field in ("mode", "profile", "scope"):
        (tmp_path / "report.json").write_text(json.dumps(report | {field: "different"}))
        with pytest.raises(StorageError):
            lab._stage(assembly, tmp_path / "output", digest)
    (tmp_path / "report.json").write_text(json.dumps(report))
    assert lab._stage(assembly, tmp_path / "output", digest).sha256 == digest
    (assembly / "assembly.json").write_bytes(witness + b" ")
    with pytest.raises(StorageError):
        lab._stage(assembly, tmp_path / "output2", digest)
