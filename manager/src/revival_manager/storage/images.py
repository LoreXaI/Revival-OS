"""Streaming capture and readback. A destination must always be a new regular file."""

import hashlib
import json
import os
import shutil
import stat
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import BinaryIO, Iterator

_BLOCK = 1024 * 1024


class StorageError(ValueError):
    """Media precondition or verification failure. Never retry a write automatically."""


@dataclass(frozen=True)
class Backup:
    path: str
    size: int
    sha256: str


def _local(path: Path) -> None:
    if os.name == "nt" and (
        path.drive.startswith("\\") or ":" in str(path)[len(path.drive):]
        or any(Path(part).is_reserved() for part in path.parts[1 if path.anchor else 0:])
    ):
        raise StorageError("Local files only")


@contextmanager
def _regular(path: Path) -> Iterator[BinaryIO]:
    _local(path)
    before = path.lstat()
    if not stat.S_ISREG(before.st_mode) or not before.st_size:
        raise StorageError("Expected a nonempty regular file")
    if hasattr(os, "O_PATH"):
        # Pin the inode before opening it for data, including across path replacement.
        handle = os.open(path, os.O_PATH | os.O_NOFOLLOW)
        try:
            if not os.path.samestat(before, os.fstat(handle)):
                raise StorageError("Input replaced")
            stream = open(f"/proc/self/fd/{handle}", "rb")
        finally:
            os.close(handle)
    else:
        stream = path.open("rb")
    with stream:
        if not os.path.samestat(before, os.fstat(stream.fileno())):
            raise StorageError("Input replaced")
        yield stream
        after = path.lstat()
        if (not os.path.samestat(before, after) or before.st_size != after.st_size
                or before.st_mtime_ns != after.st_mtime_ns or before.st_ctime_ns != after.st_ctime_ns):
            raise StorageError("Input changed during operation")


def _stream(source: BinaryIO, sink: BinaryIO | None = None) -> str:
    remaining = os.fstat(source.fileno()).st_size
    digest = hashlib.sha256()
    while remaining:
        block = source.read(min(_BLOCK, remaining))
        if not block:
            raise StorageError("Unexpected end of image")
        if sink is not None and sink.write(block) != len(block):
            raise StorageError("Short write")
        digest.update(block)
        remaining -= len(block)
    return digest.hexdigest()


def verify(image: Path, sha256: str) -> int:
    """Return the number of bytes verified against an independent digest."""
    with _regular(image) as source:
        if _stream(source) != sha256:
            raise StorageError("Image digest mismatch")
        return source.tell()


def _copy(image: Path, destination: Path, expected: str | None) -> Backup:
    _local(destination)
    if os.path.lexists(destination):
        raise StorageError("Destination already exists")
    with TemporaryDirectory(prefix=".revival-", dir=destination.parent) as temp:
        staged = Path(temp) / "pending"
        with _regular(image) as source:
            size = os.fstat(source.fileno()).st_size
            if shutil.disk_usage(temp).free < size:
                raise StorageError("Insufficient free space")
            if expected is not None:
                if _stream(source) != expected:
                    raise StorageError("Unapproved image digest")
                source.seek(0)
            with os.fdopen(os.open(staged, os.O_WRONLY | os.O_CREAT | os.O_EXCL
                                   | getattr(os, "O_BINARY", 0), 0o600), "wb") as target:
                digest = _stream(source, target)
                if expected is not None and digest != expected:
                    raise StorageError("Image changed during copy")
                target.flush()
                os.fsync(target.fileno())
        if verify(staged, digest) != size:
            raise StorageError("Readback size mismatch")
        # No replace, even when two workers finish concurrently. No fallback to overwrite.
        os.link(staged, destination)
        if os.name == "posix":
            directory = os.open(destination.parent, os.O_DIRECTORY | os.O_RDONLY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
    return Backup(str(destination), size, digest)


def capture(image: Path, destination: Path) -> Backup:
    """Preserve an existing offline image, including unknown data, without interpreting it."""
    return _copy(image, destination, None)


def simulate(assembly: Path, output: Path, sha256: str) -> Backup:
    """Rehearse writing the verified kit output to a new file, never to existing media.

    The caller supplies the approved usb.img digest independently. Layout and
    filesystem checks remain the responsibility of the release kit.
    """
    with _regular(assembly / "assembly.json") as stream:
        if os.fstat(stream.fileno()).st_size > 64 * 1024:
            raise StorageError("Unexpected assembly record size")
        try:
            record = json.load(stream)
            layout = record["layout"]
            size = layout["bytes"]
            if (record["format"] != 1 or record["platform"] != "qnap-ts419p-plus-armv5"
                    or record["sha256"]["usb.img"] != sha256
                    or type(size) is not int or not {"p1", "p2"} <= layout.keys()):
                raise StorageError("Assembly is outside the approved profile")
        except (KeyError, TypeError, json.JSONDecodeError, UnicodeError) as error:
            raise StorageError("Invalid assembly record") from error
    image = assembly / "usb.img"
    if image.lstat().st_size != size:
        raise StorageError("Assembly size mismatch")
    return _copy(image, output, sha256)
