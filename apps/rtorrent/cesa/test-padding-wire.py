#!/usr/bin/env python3
"""Verify padding on the BitTorrent wire with ordinary synthetic loopback peers."""

import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import resource
import runpy
import socket
import socketserver
import struct
import tempfile
import threading


NATIVE = runpy.run_path(str(Path(__file__).resolve().parents[1] / "web" / "test-rtorrent-reuse.py"))
BLOCK = 16 * 1024
PIECE = 4 * BLOCK
HEADER = b"\x13BitTorrent protocol" + bytes(8)
SEED_ID = b"-RQ0001-padding-seed"
LEECH_ID = b"-RQ0001-padding-user"


class Fixture:
    def __init__(self, name, entries, *, invalid_padding_hash=False):
        self.name = name
        self.spans = []
        self.data = b"".join(contents for _, contents, _ in entries)
        self.pieces = [self.data[i:i + PIECE] for i in range(0, len(self.data), PIECE)]
        hashes = [hashlib.sha1(piece).digest() for piece in self.pieces]
        if invalid_padding_hash:
            assert self.pieces[1] == bytes(PIECE)
            hashes[1] = hashlib.sha1(b"a" + bytes(PIECE - 1)).digest()
        offset = 0
        files = []
        for path, contents, padding in entries:
            file = {b"path": [path.encode()], b"length": len(contents)}
            if padding:
                file[b"attr"] = b"p"
            files.append(file)
            self.spans.append((path, offset, offset + len(contents), padding))
            offset += len(contents)
        info = {b"name": name.encode(), b"piece length": PIECE, b"files": files, b"pieces": b"".join(hashes)}
        self.infohash = hashlib.sha1(NATIVE["bencode"](info)).digest()
        self.hash = self.infohash.hex().upper()
        self.manifest = NATIVE["bencode"]({b"announce": b"http://127.0.0.1:1/announce", b"info": info})

    def padding(self, request):
        index, offset, size = request
        first = index * PIECE + offset
        last = first + size
        return sum(max(0, min(last, end) - max(first, start))
                   for _, start, end, padding in self.spans if padding)

    def request_ranges(self, available):
        return [(index, offset, min(BLOCK, len(piece) - offset))
                for index, piece in enumerate(self.pieces) if index in available
                for offset in range(0, len(piece), BLOCK)]

    def verify_files(self, root):
        destination = root / "downloads" / self.name
        physical = []
        for filename, first, last, padding in self.spans:
            path = destination / filename
            expected = self.data[first:last]
            if padding:
                assert not path.exists(), path.name
                physical.append(bytes(last - first))
            else:
                observed = path.read_bytes()
                assert hashlib.sha256(observed).digest() == hashlib.sha256(expected).digest(), path.name
                physical.append(observed)
        assert hashlib.sha256(b"".join(physical)).digest() == hashlib.sha256(self.data).digest()


def patterned(length, label):
    return hashlib.shake_128(label).digest(length)


def padding_fixture(name, **options):
    first = 12000
    cross = 26000
    return Fixture(name, (
        ("left", patterned(first, b"left"), False),
        ("pad-cross", bytes(cross), True),
        ("right", patterned(PIECE - first - cross, b"right"), False),
        ("pad-piece", bytes(PIECE), True),
        ("data-left", patterned(BLOCK, b"data-left"), False),
        ("pad-three", bytes(3 * BLOCK), True),
        ("data-final", patterned(BLOCK, b"data-final"), False),
        ("pad-short-final", bytes(8113), True),
    ), **options)


def receive_exact(sock, length):
    data = bytearray()
    while len(data) < length:
        part = sock.recv(length - len(data))
        if not part:
            raise EOFError
        data.extend(part)
    return bytes(data)


def send_message(sock, message_id, body=b""):
    sock.sendall(struct.pack("!IB", len(body) + 1, message_id) + body)


def receive_message(sock):
    size = struct.unpack("!I", receive_exact(sock, 4))[0]
    assert size <= BLOCK + 64, size
    return receive_exact(sock, size)


def bitfield(count, available):
    field = bytearray((count + 7) // 8)
    for index in available:
        field[index // 8] |= 0x80 >> (index % 8)
    return bytes(field)


@contextmanager
def wire_seed(fixture, available):
    requested = []
    failures = []

    class Seed(socketserver.BaseRequestHandler):
        def handle(self):
            sock = self.request
            sock.settimeout(8)
            try:
                handshake = receive_exact(sock, 68)
                assert handshake[:20] == HEADER[:20] and handshake[28:48] == fixture.infohash
                sock.sendall(HEADER + fixture.infohash + SEED_ID)
                send_message(sock, 5, bitfield(len(fixture.pieces), available))
                while True:
                    message = receive_message(sock)
                    if message[:1] == b"\x02":
                        send_message(sock, 1)
                    elif message[:1] == b"\x06":
                        request = struct.unpack("!III", message[1:])
                        index, offset, size = request
                        assert index in available and 0 < size <= BLOCK and offset + size <= len(fixture.pieces[index])
                        requested.append(request)
                        send_message(sock, 7, struct.pack("!II", index, offset) + fixture.pieces[index][offset:offset + size])
            except (EOFError, ConnectionResetError, BrokenPipeError, TimeoutError):
                return
            except Exception as error:
                failures.append(error)

    with socketserver.ThreadingTCPServer(("127.0.0.1", 0), Seed) as server:
        server.daemon_threads = True
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True)
        thread.start()
        try:
            yield server.server_address[1], requested
        finally:
            server.shutdown()
            thread.join(timeout=3)
            assert not failures, failures


def legacy_upload_check(fixture, rpc):
    requests = fixture.request_ranges(range(len(fixture.pieces)))
    uploaded = 0
    with socket.create_connection(("127.0.0.1", rpc("network.listen.port", "")), timeout=8) as legacy:
        legacy.sendall(HEADER + fixture.infohash + LEECH_ID)
        handshake = receive_exact(legacy, 68)
        assert handshake[28:48] == fixture.infohash
        send_message(legacy, 5, bitfield(len(fixture.pieces), ()))
        send_message(legacy, 2)
        while receive_message(legacy)[:1] != b"\x01":
            pass
        for index, offset, size in requests:
            send_message(legacy, 6, struct.pack("!III", index, offset, size))
            while True:
                message = receive_message(legacy)
                if message[:1] == b"\x07":
                    break
                assert message[:1] != b"\x00", "legacy fixture was choked while waiting for payload"
            assert struct.unpack("!II", message[1:9]) == (index, offset)
            payload = message[9:]
            assert payload == fixture.pieces[index][offset:offset + size]
            uploaded += len(payload)
    assert uploaded == len(fixture.data)
    return uploaded


def load(fixture, rpc, root):
    manifest = root / "test.torrent"
    manifest.write_bytes(fixture.manifest)
    rpc("load.start_verbose", "", str(manifest), "d.custom.set=revival_completion,full")
    NATIVE["wait_for"]("fixture active after initial verification",
                       lambda: rpc("d.is_active", fixture.hash) and rpc("d.is_hash_checked", fixture.hash))


def summarize(fixture, requests, **extra):
    padding = sum(fixture.padding(request) for request in requests)
    total = sum(size for _, _, size in requests)
    print(json.dumps({"case": fixture.name, "logical_bytes": len(fixture.data),
                      "wire_payload_bytes": total, "wire_padding_bytes": padding,
                      "request_ranges": sorted(requests), **extra}, sort_keys=True))


def assert_requests(fixture, actual, available, optimized):
    expected = fixture.request_ranges(available)
    if optimized:
        expected = [request for request in expected if fixture.padding(request) != request[2]]
    assert sorted(actual) == sorted(expected), (actual, expected)


def full_download(args, fixture, root, already_complete, *, test_upload=False):
    all_pieces = set(range(len(fixture.pieces)))
    with NATIVE["daemon"](args, root, config=args.config) as rpc, wire_seed(fixture, all_pieces) as (port, requests):
        load(fixture, rpc, root)
        assert rpc("d.completed_chunks", fixture.hash) == len(already_complete)
        assert rpc("d.down.total", fixture.hash) == 0
        rpc("add_peer", fixture.hash, f"127.0.0.1:{port}")
        NATIVE["wait_for"]("torrent complete after full final verification",
                           lambda: rpc("d.complete", fixture.hash) and rpc("d.is_hash_checked", fixture.hash))
        assert_requests(fixture, requests, all_pieces - already_complete, args.optimized)
        fixture.verify_files(root)
        assert rpc("d.down.total", fixture.hash) == sum(size for _, _, size in requests)
        extra = {"initial_pieces": len(already_complete)}
        if test_upload:
            extra["legacy_uploaded_bytes"] = legacy_upload_check(fixture, rpc)
        summarize(fixture, requests, **extra)


def resume_download(args, fixture, root):
    initial = {1}
    partial = {2}
    all_pieces = set(range(len(fixture.pieces)))
    available = partial.copy()
    with wire_seed(fixture, available) as (port, requests):
        address = f"127.0.0.1:{port}"
        with NATIVE["daemon"](args, root, config=args.config) as rpc:
            load(fixture, rpc, root)
            rpc("add_peer", fixture.hash, address)
            NATIVE["wait_for"]("a piece with padding was transferred before restart",
                               lambda: rpc("d.completed_chunks", fixture.hash) == len(initial | partial))
            assert not rpc("d.complete", fixture.hash)
            assert_requests(fixture, requests, partial, args.optimized)
            assert rpc("d.save_full_session", fixture.hash)
        first = requests.copy()
        available.update(all_pieces)
        with NATIVE["daemon"](args, root, config=args.config) as rpc:
            NATIVE["wait_for"]("the partial padding transfer resumes",
                               lambda: rpc("d.is_active", fixture.hash) and rpc("d.is_hash_checked", fixture.hash))
            assert rpc("d.completed_chunks", fixture.hash) >= len(initial | partial)
            rpc("add_peer", fixture.hash, address)
            try:
                NATIVE["wait_for"]("the resumed torrent completes", lambda: rpc("d.complete", fixture.hash))
            except AssertionError as error:
                state = {key: rpc("d." + key, fixture.hash) for key in
                         ("is_active", "completed_chunks", "peers_connected", "message", "bitfield")}
                raise AssertionError((str(error), state, requests)) from error
            assert_requests(fixture, requests[len(first):], all_pieces - initial - partial, args.optimized)
            fixture.verify_files(root)
            summarize(fixture, requests, request_ranges_before_restart=sorted(first))


def invalid_padding_check(args, root):
    fixture = padding_fixture("InvalidPaddingHash", invalid_padding_hash=True)
    errors = root / "storage-errors.log"
    settings = (f"log.open_file=fixture_storage,{errors},protocol_storage_errors",)
    with NATIVE["daemon"](args, root, config=args.config, settings=settings) as rpc:
        manifest = root / "test.torrent"
        manifest.write_bytes(fixture.manifest)
        rpc("load.start_verbose", "", str(manifest))
        NATIVE["wait_for"]("an invalid padding hash stops verification",
                           lambda: rpc("d.hashing_failed", fixture.hash))
        assert not rpc("d.complete", fixture.hash)
        assert not rpc("d.is_open", fixture.hash) and not rpc("d.is_active", fixture.hash)
        assert rpc("d.completed_chunks", fixture.hash) == 0
    diagnostic = "Padding-only piece does not match the SHA-1 of zero bytes."
    assert diagnostic in errors.read_text()
    print(json.dumps({"case": fixture.name, "completed": False, "diagnostic": diagnostic}, sort_keys=True))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("rtorrent", "qemu", "target"):
        parser.add_argument(name, type=lambda path: Path(path).absolute())
    parser.add_argument("--lib", type=lambda path: Path(path).absolute(), required=True)
    parser.add_argument("--config", type=lambda path: Path(path).absolute(), default=NATIVE["CONFIG"])
    parser.add_argument("--optimized", action="store_true", help="expect the locally generated padding blocks")
    args = parser.parse_args()
    args.trace = None
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    os.environ["REVIVAL_LIBTORRENT_CESA"] = "0"
    assert len(HEADER) == 28 and len(SEED_ID) == len(LEECH_ID) == 20
    with tempfile.TemporaryDirectory(prefix="rc25-padding-wire-") as directory:
        root = Path(directory)
        fixture = padding_fixture("PaddingWire")
        full_download(args, fixture, root / "mixed", {1}, test_upload=True)
        plain = Fixture("OrdinaryWire", (("payload", patterned(PIECE + 2 * BLOCK + 509, b"plain"), False),))
        full_download(args, plain, root / "plain", set())
        resume_download(args, padding_fixture("PaddingResume"), root / "resume")
        if args.optimized:
            invalid_padding_check(args, root / "invalid")


if __name__ == "__main__":
    main()
