#!/usr/bin/env python3
"""Check that each finished magnet releases its parsed metadata when erased."""

import argparse
from contextlib import contextmanager
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import socketserver
import struct
import subprocess
import threading
import tempfile


HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("reuse", HERE / "test-rtorrent-reuse.py")
reuse = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reuse)


def allocated(directory):
    report = directory / "allocations"
    previous = report.stat().st_size if report.exists() else 0
    (directory / "request").touch()
    reuse.wait_for("guest allocator sample", lambda: report.exists() and report.stat().st_size > previous)
    arena, mmapped = map(int, report.read_text().splitlines()[-1].split())
    return arena + mmapped


@contextmanager
def metadata_peer(digest, info):
    """Serve the synthetic BEP 9 info dictionary on loopback; no payload connection."""
    transfers = []

    class Peer(socketserver.StreamRequestHandler):
        def message(self, payload):
            self.wfile.write(struct.pack(">I", len(payload)) + payload)

        def handle(self):
            self.connection.settimeout(8)
            handshake = self.rfile.read(68)
            assert len(handshake) == 68 and handshake[28:48] == digest
            extensions = bytes([0, 0, 0, 0, 0, 16, 0, 0])
            self.wfile.write(handshake[:20] + extensions + digest + b"-RV0001-123456789012")
            self.message(bytes([20, 0]) + reuse.bencode({b"m": {b"ut_metadata": 1},
                                                         b"metadata_size": len(info)}))
            extension_id = None
            served = set()
            block = 16384
            while len(served) < (len(info) + block - 1) // block:
                length, = struct.unpack(">I", self.rfile.read(4))
                assert length < 65536
                request = self.rfile.read(length)
                if request[:2] == bytes([20, 0]):
                    extension_id = int(re.search(rb"11:ut_metadatai([0-9]+)e", request)[1])
                elif request[:2] == bytes([20, 1]):
                    assert extension_id and b"8:msg_typei0e" in request
                    index = int(re.search(rb"5:piecei([0-9]+)e", request)[1])
                    assert index * block < len(info)
                    response = reuse.bencode({b"msg_type": 1, b"piece": index, b"total_size": len(info)})
                    self.message(bytes([20, extension_id]) + response + info[index * block:(index + 1) * block])
                    served.add(index)
            transfers.append(len(info))

    with socketserver.TCPServer(("127.0.0.1", 0), Peer) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield server.server_address[1], transfers
        finally:
            server.shutdown()
            thread.join()


def qualify(args, work):
    probe = work / "probe.so"
    subprocess.run([args.cc, "-shared", "-fPIC", "-O2", "-Wall", "-Wextra", "-Werror",
                    "-pthread", HERE / "test-magnet-memory-probe.c", "-o", probe], check=True)

    entries = [{b"length": 1, b"path": [b"archive", f"group-{i // 50}".encode(),
                                        f"sample-{i:05d}".encode()]} for i in range(2049)]
    info = reuse.bencode({b"name": b"MemoryFixture", b"files": entries, b"piece length": reuse.PIECE,
                          b"pieces": hashlib.sha1(bytes(len(entries))).digest()})
    digest = hashlib.sha1(info).digest()
    hash_id = digest.hex().upper()
    original = reuse.arm_command
    client_dir = work / "client"
    reuse.arm_command = lambda a: original(a) + ["-E", f"LD_PRELOAD={probe}",
                                                  "-E", f"REVIVAL_TEST_ALLOCATIONS={work}"]
    try:
        with metadata_peer(digest, info) as (port, transfers), reuse.daemon(args, client_dir) as client:
            results = []
            for cycle in range(3):
                # Empty directories ensure that all handoffs follow a new metadata exchange.
                target = client_dir / "downloads" / f"magnet-{cycle}"
                target.mkdir()
                client("load.start_verbose", "", "magnet:?xt=urn:btih:" + hash_id +
                       "&tr=http%3A%2F%2F127.0.0.1%3A1%2Fannounce",
                       "d.directory_base.set=" + str(target), "d.custom.set=revival_metadata_only,1")
                reuse.wait_for("active metadata download",
                               lambda: client("d.is_meta", hash_id) and client("d.is_active", hash_id))
                client("add_peer", hash_id, f"127.0.0.1:{port}")
                reuse.wait_for("paused payload descriptor", lambda: not client("d.is_meta", hash_id) and
                               client("d.revival_metadata_only", hash_id))
                assert not client("d.is_open", hash_id) and not client("d.is_active", hash_id)
                assert transfers == [len(info)] * (cycle + 1)
                client("d.erase", hash_id)
                assert not client("download_list", "")
                results.append(allocated(work))
    finally:
        reuse.arm_command = original
    print(json.dumps({"metadata_bytes": len(info), "file_count": len(entries),
                      "guest_allocated_bytes_after_each_erase": results}), flush=True)
    # Allow bookkeeping noise after the first cycle. Retaining two additional
    # parsed 2,049-file dictionaries exceeds this allowance on the ARM build.
    assert max(results) - min(results) < 512 * 1024, "magnet metadata allocations accumulate"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("rtorrent", "qemu", "target", "cc"):
        parser.add_argument(name, type=lambda s: Path(s).absolute())
    parser.add_argument("--lib", type=lambda s: Path(s).absolute())
    args = parser.parse_args()
    args.trace = None
    with tempfile.TemporaryDirectory(prefix="rv-mem-") as directory:
        qualify(args, Path(directory))


if __name__ == "__main__":
    main()
