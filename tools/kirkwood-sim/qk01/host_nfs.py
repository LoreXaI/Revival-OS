"""QK-01 NFSv3 client. Only the two loopback forwards of a disposable guest.

libnfs speaks RPC in userspace. There is no host mount or network discovery.
Keep the synchronous C API in a bounded child, as for the SMB reader.
"""
from contextlib import contextmanager
import ctypes as c
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

HOST = b"127.0.0.1"
EXPORT = b"/srv/revival/data"
FILE = b"/qk/nfs"
MIB = 1 << 20
ABI = "libnfs.so.14"


def _library():
    # The read/write ABI changed in newer libnfs releases.
    lib = c.CDLL(ABI)
    ptr, text, num = c.c_void_p, c.c_char_p, c.c_int
    for name, result, *args in (
        ("init_context", ptr),
        ("destroy_context", None, ptr),
        ("parse_url_dir", ptr, ptr, text),
        ("destroy_url", None, ptr),
        ("mount", num, ptr, text, text),
        ("umount", num, ptr),
        ("open2", num, ptr, text, num, num, c.POINTER(ptr)),
        ("write", num, ptr, ptr, c.c_uint64, text),
        ("read", num, ptr, ptr, c.c_uint64, ptr),
        ("fsync", num, ptr, ptr),
        ("close", num, ptr, ptr),
    ):
        fn = getattr(lib, "nfs_" + name)
        fn.restype, fn.argtypes = result, args
    return lib


def _check(rc, operation):
    if rc != 0:
        raise OSError(f"libnfs {operation} failed ({rc})")


@contextmanager
def _session(lib, mount_port, nfs_port):
    ctx = lib.nfs_init_context()
    if not ctx:
        raise MemoryError("libnfs context")
    try:
        # Explicit ports avoid portmapper. No read-ahead or other exports.
        options = f"?version=3&mountport={mount_port}&nfsport={nfs_port}&uid=65534&gid=65534"
        url = lib.nfs_parse_url_dir(ctx, b"nfs://" + HOST + EXPORT + options.encode() +
                                   b"&autoreconnect=0&auto-traverse-mounts=0&readahead=0")
        if not url:
            raise ValueError("libnfs URL")
        lib.nfs_destroy_url(url)
        _check(lib.nfs_mount(ctx, HOST, EXPORT), "mount RPC")
        try:
            yield ctx
        finally:
            _check(lib.nfs_umount(ctx), "umount RPC")
    finally:
        lib.nfs_destroy_context(ctx)


@contextmanager
def _handle(lib, ctx, flags):
    fh = c.c_void_p()
    _check(lib.nfs_open2(ctx, FILE, flags, 0o600, c.byref(fh)), "open")
    try:
        yield fh
    finally:
        _check(lib.nfs_close(ctx, fh), "close")


def _run(mount_port, nfs_port, data, mode, ready=None, go=None):
    if (any(type(p) is not int or not 1024 <= p <= 65535 for p in (mount_port, nfs_port))
            or mount_port == nfs_port or mode not in ("free", "limited") or not data):
        raise ValueError("invalid host NFS demand")
    if ready is not None or go is not None:
        if not (ready and go and ready.is_absolute() and go.is_absolute()
                and ready != go and not ready.exists() and not go.exists()):
            raise ValueError("invalid NFS barrier")

    pause = 125 if mode == "limited" else 0
    lib = _library()
    start = time.monotonic_ns()
    with _session(lib, mount_port, nfs_port) as ctx:
        with _handle(lib, ctx, os.O_CREAT | os.O_EXCL | os.O_WRONLY) as fh:
            for offset in range(0, len(data), 65536):
                chunk = data[offset:offset+65536]
                if lib.nfs_write(ctx, fh, len(chunk), chunk) != len(chunk):
                    raise OSError("incomplete NFS write")
            _check(lib.nfs_fsync(ctx, fh), "fsync")
        with _handle(lib, ctx, os.O_RDONLY) as fh:
            buf = c.create_string_buffer(MIB)
            sha = hashlib.sha256()
            if ready is not None:
                ready.touch(mode=0o600, exist_ok=False)
                while not go.is_file():
                    time.sleep(.002)
            read_start = time.monotonic_ns()
            for offset in range(0, len(data), MIB):
                size = min(MIB, len(data)-offset)
                if lib.nfs_read(ctx, fh, size, buf) != size:
                    raise OSError("incomplete NFS read")
                sha.update(buf.raw[:size])
                if pause and offset + size < len(data):
                    time.sleep(pause/1000)
            read_end = time.monotonic_ns()
            if lib.nfs_read(ctx, fh, 1, buf) != 0 or sha.digest() != hashlib.sha256(data).digest():
                raise ValueError("NFS length or digest mismatch")
    return dict(client=ABI, start_ns=start, end_ns=time.monotonic_ns(),
                read_start_ns=read_start, read_end_ns=read_end,
                read_B=len(data), write_B=len(data), sha256=sha.hexdigest(), pause_ms=pause)


def transfer(mount_port, nfs_port, data, mode, timeout_s, ready=None, go=None):
    """PUT and verified GET. Optional fresh marker paths synchronize mixed readers."""
    if (ready is None) != (go is None):
        raise ValueError("both NFS barrier paths required")
    command = [sys.executable, "-B", __file__, str(mount_port), str(nfs_port), mode]
    if ready is not None:
        command.extend((ready, go))
    result = subprocess.run(command, input=data, capture_output=True, timeout=timeout_s)
    if result.returncode:
        raise RuntimeError(f"NFS host client failed ({result.returncode}): "
                           + result.stderr.decode(errors="replace").strip().split("\n")[-1])
    return json.loads(result.stdout)


if __name__ == "__main__":
    result = _run(int(sys.argv[1]), int(sys.argv[2]), sys.stdin.buffer.read(),
                  sys.argv[3], *map(Path, sys.argv[4:]))
    libs = {line.split()[-1] for line in Path("/proc/self/maps").read_text().splitlines()
            if "/libnfs.so.14" in line}
    if len(libs) != 1:
        raise RuntimeError("expected a single libnfs mapping")
    result["library_sha256"] = hashlib.sha256(Path(libs.pop()).read_bytes()).hexdigest()
    print(json.dumps(result))
