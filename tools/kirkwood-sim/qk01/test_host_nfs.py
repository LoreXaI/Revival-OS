"""Offline checks for QK-01's host NFS workload and its failure boundaries."""
import ctypes as c
import hashlib
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import host_nfs as client


class FakeNFS:
    def __init__(self):
        self.payload = bytearray()
        self.requests = []
        self.events = []
        self.position = 0

    def nfs_init_context(self):
        return 1

    def nfs_parse_url_dir(self, ctx, url):
        self.url = url
        return 2

    def nfs_destroy_url(self, url):
        pass

    def nfs_mount(self, ctx, host, export):
        self.mount = (host, export)
        return 0

    def nfs_open2(self, ctx, file, flags, mode, handle):
        self.events.append((file, flags))
        return 0

    def nfs_write(self, ctx, handle, count, data):
        self.payload.extend(data)
        return count

    def nfs_fsync(self, ctx, handle):
        self.events.append("fsync")
        return 0

    def nfs_read(self, ctx, handle, count, buf):
        self.requests.append(count)
        data = bytes(self.payload[self.position:self.position+count])
        c.memmove(buf, data, len(data))
        self.position += len(data)
        return len(data)

    def nfs_close(self, ctx, handle):
        self.events.append("close")
        return 0

    def nfs_umount(self, ctx):
        self.events.append("umnt")
        return 0

    def nfs_destroy_context(self, ctx):
        self.events.append("free")


class HostRPC(unittest.TestCase):
    def test_direct_mount_program_and_bounded_stall(self):
        try:
            client._library()
        except OSError:
            self.skipTest("optional libnfs.so.14 unavailable")
        # No replies. The deadline must reap the process while the call
        # is still pending. Inspect only the RPC header, never AUTH_SYS.
        with socket.socket() as mount, socket.socket() as nfs:
            mount.bind(("127.0.0.1", 0))
            nfs.bind(("127.0.0.1", 0))
            mount.listen(1)
            mount.settimeout(1)
            with self.assertRaises(subprocess.TimeoutExpired):
                client.transfer(mount.getsockname()[1], nfs.getsockname()[1], b"qk", "free", 1)
            with mount.accept()[0] as peer:
                peer.settimeout(1)
                header = peer.recv(24, socket.MSG_WAITALL)
            self.assertEqual(int.from_bytes(header[16:20], "big"), 100005)
            self.assertEqual(int.from_bytes(header[20:24], "big"), 3)


class HostNFS(unittest.TestCase):
    def setUp(self):
        self.lib = FakeNFS()
        self.patch = patch.object(client, "_library", return_value=self.lib)
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def test_roundtrip(self):
        data = bytes(client.MIB) + b"QK01-0000000419\n"
        with patch.object(client.time, "sleep") as pause:
            r = client._run(30201, 30202, data, "limited")
        pause.assert_called_once_with(.125)
        self.assertEqual(self.lib.mount, (b"127.0.0.1", b"/srv/revival/data"))
        self.assertIn(b"version=3&mountport=30201&nfsport=30202&", self.lib.url)
        self.assertEqual(self.lib.payload, data)
        self.assertEqual(self.lib.requests, [client.MIB, 16, 1])
        self.assertEqual(self.lib.events, [
            (b"/qk/nfs", os.O_CREAT | os.O_EXCL | os.O_WRONLY), "fsync", "close",
            (b"/qk/nfs", os.O_RDONLY), "close", "umnt", "free"])
        self.assertEqual(r["sha256"], hashlib.sha256(data).hexdigest())
        ticks = [r[k] for k in ("start_ns", "read_start_ns", "read_end_ns", "end_ns")]
        self.assertEqual(ticks, sorted(ticks))

    def test_failed_write(self):
        self.lib.nfs_write = lambda *_: 1
        with self.assertRaises(OSError):
            client._run(30201, 30202, b"example", "free")
        self.assertEqual(self.lib.events[1:], ["close", "umnt", "free"])

    def test_missing_bytes(self):
        self.lib.nfs_read = lambda *_: 0
        with self.assertRaises(OSError):
            client._run(30201, 30202, b"example", "free")
        self.assertEqual(self.lib.events[-3:], ["close", "umnt", "free"])

    def test_digest_and_eof(self):
        for changed in (b"exampLe", b"example!"):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                self.lib.position = 0
                self.lib.nfs_fsync = lambda *_: setattr(self.lib, "payload", bytearray(changed)) or 0
                client._run(30201, 30202, b"example", "free")

    def test_barrier_and_stale_paths(self):
        with tempfile.TemporaryDirectory() as work:
            ready, go = Path(work)/"ready", Path(work)/"go"

            def release(_):
                self.assertTrue(ready.is_file())
                self.assertEqual(self.lib.requests, [])
                go.touch()
            with patch.object(client.time, "sleep", side_effect=release):
                client._run(30201, 30202, b"example", "free", ready, go)
            with self.assertRaises(ValueError):
                client._run(30201, 30202, b"example", "free", ready, go)

    def test_port_validation(self):
        for ports in [(0, 2049), (111, 2049), (2049, 2049), (65536, 2049)]:
            with self.subTest(ports=ports), self.assertRaises(ValueError):
                client._run(*ports, b"example", "free")
        self.assertEqual(self.lib.events, [])


if __name__ == "__main__":
    unittest.main()
