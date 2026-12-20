"""Temporary sparse QEMU member via NBD over a private Unix socket.

Only the basic fixed-newstyle subset requested by this QEMU lab is supported.
https://github.com/NetworkBlockDevice/nbd/blob/master/doc/proto.md
"""
import os
import socket
import struct
import threading
import time

MAX_EVENTS = 100_000
OPTIONS = 0x49484156454F5054
REPLY = 0x3E889045565A9
MIB = 1024 ** 2


def take(sock, n):
    data = bytearray()
    while len(data) < n:
        part = sock.recv(n - len(data))
        if not part:
            raise EOFError("NBD client detached")
        data.extend(part)
    return bytes(data)


def negotiate(sock, size):
    sock.sendall(struct.pack(">8sQH", b"NBDMAGIC", OPTIONS, 3))
    flags, = struct.unpack(">I", take(sock, 4))
    # HAS_FLAGS, SEND_FLUSH, SEND_FUA. No trim, caching, or write-zeroes.
    export = struct.pack(">QH", size, 1 | 4 | 8)
    for _ in range(32):
        magic, opt, n = struct.unpack(">QII", take(sock, 16))
        if magic != OPTIONS or n > 65536:
            raise ValueError("invalid NBD negotiation")
        take(sock, n)
        if opt == 1:  # EXPORT_NAME
            sock.sendall(export + (b"" if flags & 2 else bytes(124)))
            return
        if opt in (6, 7):  # INFO / GO
            sock.sendall(struct.pack(">QIIIH", REPLY, opt, 3, 12, 0) + export)
            sock.sendall(struct.pack(">QIII", REPLY, opt, 1, 0))
            if opt == 7:
                return
        else:
            sock.sendall(struct.pack(">QIII", REPLY, opt, 0x80000001, 0))
    raise RuntimeError("NBD negotiation limit")


class Member:
    def __init__(self, work, name, config):
        self.name = name
        self.path = work / (name + ".raw")
        self.address = work / (name + ".sock")
        self.size = config["member_mib"] * MIB
        self.rate = config["member_mib_s"] * MIB
        self.probe = config["probe"]
        self.count = 0
        self.errors = []
        self.events = []
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self.serve, name="qk-nbd-" + name)
        self.listener = socket.socket(socket.AF_UNIX)
        self.conn = None

    def listen(self):
        self.listener.bind(str(self.address))
        self.listener.listen(1)
        self.listener.settimeout(.2)

    def cli(self):
        return ["-drive", f"file=nbd:unix:{self.address},if=scsi,format=raw,"
                f"throttling.bps-total={self.rate},cache=writeback"]

    def serve(self):
        try:
            while not self.stop.is_set():
                try:
                    self.conn, _ = self.listener.accept()
                    break
                except socket.timeout:
                    continue
            if self.conn is None:
                return
            with self.conn as sock, self.path.open("xb+", buffering=0) as disk:
                disk.truncate(self.size)
                negotiate(sock, self.size)
                while True:
                    request = take(sock, 28)
                    if self.probe:
                        begin = time.monotonic_ns()
                    magic, flags, op, handle, off, n = struct.unpack(">IHHQQI", request)
                    if (magic != 0x25609513 or flags & ~1 or n > 32*MIB or
                            off % 512 or n % 512 or off+n > self.size):
                        raise ValueError("invalid block request")
                    if op == 2:  # DISC
                        break
                    if op not in (0, 1, 3) or ((op == 3) != (n == 0)):
                        raise ValueError("unexpected NBD operation")
                    disk.seek(off)
                    reply = struct.pack(">IIQ", 0x67446698, 0, handle)
                    if op == 0:
                        data = disk.read(n)
                        if len(data) != n:
                            raise IOError("short member read")
                        reply += data
                    elif op == 1:
                        if disk.write(take(sock, n)) != n:
                            raise IOError("short member write")
                    if op == 3 or flags & 1:
                        os.fdatasync(disk.fileno())
                    sock.sendall(reply)
                    self.count += 1
                    if self.probe:
                        end = time.monotonic_ns()
                        if self.count > MAX_EVENTS:
                            raise RuntimeError("NBD trace capacity exceeded")
                        self.events.append(dict(id=f"{self.name}-{self.count:05d}",
                            member=self.name, op=("read", "write", None, "flush")[op],
                            sector=off // 512, sectors=n // 512, submit=begin, complete=end,
                            fua=bool(flags & 1), status="ok", clock="host"))
        except Exception as e:
            self.errors.append(f"{self.name}: {type(e).__name__} {e}")

    def close(self):
        self.stop.set()
        if self.thread.ident is not None:
            self.thread.join(1)
            if self.thread.is_alive() and self.conn is not None:
                try:
                    self.conn.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
                self.thread.join(2)
        self.listener.close()
        if self.thread.is_alive():
            raise RuntimeError("member did not stop")
