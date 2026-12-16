"""Small synchronous Win32 disk interface. No drive letters or arbitrary device paths."""

import ctypes as c
import struct
import sys
from ctypes import wintypes as w
from dataclasses import dataclass

from .images import StorageError


@dataclass(frozen=True)
class Identity:
    number: int
    guid: bytes
    flags: int
    bus: int
    removable: bool
    serial: str
    capacity: int
    sector: int


def _decode(device: bytes, descriptor: bytes, geometry: bytes) -> Identity:
    """Parse the returned bytes, rejecting truncated or ambiguous device records."""
    if len(device) < 40 or len(descriptor) < 36 or len(geometry) < 32:
        raise StorageError("Incomplete Win32 storage data")
    version, size, flags, kind, number, guid, part = struct.unpack_from(
        "<5I16sI", device
    )
    if (
        version != 40
        or not 40 <= size <= len(device)
        or kind != 7
        or part not in (0, 0xFFFFFFFF)
    ):
        raise StorageError("Expected a whole disk")
    length = struct.unpack_from("<I", descriptor, 4)[0]
    offset, bus = struct.unpack_from("<II", descriptor, 24)
    if not 36 <= length <= len(descriptor) or descriptor[8] != 0:
        raise StorageError("Invalid storage descriptor")
    serial = ""
    if offset and offset != 0xFFFFFFFF:
        if not 36 <= offset < length or descriptor.find(b"\0", offset, length) < 0:
            raise StorageError("Invalid serial descriptor")
        serial = descriptor[offset:length].split(b"\0", 1)[0].decode("ascii").strip()
    sector, capacity = struct.unpack_from("<IQ", geometry, 20)
    return Identity(
        number, guid, flags, bus, descriptor[10] == 1, serial, capacity, sector
    )


class NativeDisk:
    """Keep the original exclusive handle throughout preflight, backup and readback."""

    def __init__(self, number: int):
        if sys.platform != "win32" or type(number) is not int or number <= 0:
            raise StorageError("Unsupported disk")
        self.number = number
        self.api = c.WinDLL("kernel32", use_last_error=True)
        for name, result, arguments in (
            (
                "CreateFileW",
                w.HANDLE,
                (w.LPCWSTR, w.DWORD, w.DWORD, w.LPVOID, w.DWORD, w.DWORD, w.HANDLE),
            ),
            (
                "DeviceIoControl",
                w.BOOL,
                (
                    w.HANDLE,
                    w.DWORD,
                    w.LPVOID,
                    w.DWORD,
                    w.LPVOID,
                    w.DWORD,
                    w.LPDWORD,
                    w.LPVOID,
                ),
            ),
            ("SetFilePointerEx", w.BOOL, (w.HANDLE, c.c_longlong, w.LPVOID, w.DWORD)),
            ("ReadFile", w.BOOL, (w.HANDLE, w.LPVOID, w.DWORD, w.LPDWORD, w.LPVOID)),
            ("WriteFile", w.BOOL, (w.HANDLE, w.LPVOID, w.DWORD, w.LPDWORD, w.LPVOID)),
            ("FlushFileBuffers", w.BOOL, (w.HANDLE,)),
            ("CloseHandle", w.BOOL, (w.HANDLE,)),
        ):
            function = getattr(self.api, name)
            function.argtypes, function.restype = arguments, result

    def __enter__(self):
        # GENERIC_READ | GENERIC_WRITE, no sharing, OPEN_EXISTING,
        # FILE_FLAG_NO_BUFFERING | FILE_FLAG_WRITE_THROUGH.
        self.handle = self.api.CreateFileW(
            rf"\\.\PhysicalDrive{self.number}", 0xC0000000, 0, None, 3, 0xA0000000, None
        )
        if self.handle == w.HANDLE(-1).value:
            raise c.WinError(c.get_last_error())
        return self

    def __exit__(self, exc_type, exc, traceback):
        if not self.api.CloseHandle(self.handle) and exc is None:
            raise StorageError("RECOVERY_REQUIRED. Disk close failed.")

    def _query(self, code, size, payload=None):
        data = c.create_string_buffer(size) if size else None
        count = w.DWORD()
        if not self.api.DeviceIoControl(
            self.handle,
            code,
            payload,
            len(payload or b""),
            data,
            size,
            c.byref(count),
            None,
        ):
            raise c.WinError(c.get_last_error())
        return data.raw[: count.value] if data is not None else b""

    def identity(self) -> Identity:
        # Windows SDK winioctl.h, STORAGE_GET_DEVICE_NUMBER_EX,
        # STORAGE_QUERY_PROPERTY (StorageDeviceProperty), DISK_GET_DRIVE_GEOMETRY_EX.
        result = _decode(
            self._query(0x2D1084, 128),
            self._query(0x2D1400, 16384, bytes(12)),
            self._query(0x700A0, 4096),
        )
        if result.number != self.number:
            raise StorageError("Disk number changed")
        self._query(0x70024, 0)  # DISK_IS_WRITABLE
        if self._query(0x7405C, 8) != struct.pack("<Q", result.capacity):
            raise StorageError("Disk length changed")
        return result

    def change_count(self) -> int:
        data = self._query(0x2D4800, 4)  # STORAGE_CHECK_VERIFY
        if len(data) != 4:
            raise StorageError("Media change counter unavailable")
        return int.from_bytes(data, "little")

    def transfer(self, offset: int, block: memoryview, *, write: bool) -> None:
        if not self.api.SetFilePointerEx(self.handle, offset, None, 0):
            raise c.WinError(c.get_last_error())
        command = self.api.WriteFile if write else self.api.ReadFile
        count = w.DWORD()
        pointer = c.addressof(c.c_ubyte.from_buffer(block))
        if not command(self.handle, pointer, len(block), c.byref(count), None):
            raise c.WinError(c.get_last_error())
        if count.value != len(block):
            raise StorageError("Short disk transfer")

    def flush(self) -> None:
        if not self.api.FlushFileBuffers(self.handle):
            raise c.WinError(c.get_last_error())
