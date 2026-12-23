#!/usr/bin/env python3
"""Replay BEP 9 on ARM rTorrent with a loopback tracker and one synthetic seed."""

import argparse
from contextlib import contextmanager
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import runpy
import socket
import socketserver
import struct
import tempfile
import threading
import time
from urllib.parse import quote
import xmlrpc.client


reuse = runpy.run_path(str(Path(__file__).with_name("test-rtorrent-reuse.py")))
bencode = reuse["bencode"]
LOCAL = "127.0.0.1"
DATA = b"Q" * 16384
INFO = bencode({b"name": b"Case", b"piece length": len(DATA), b"length": len(DATA),
                b"pieces": hashlib.sha1(DATA).digest()})
DIGEST = hashlib.sha1(INFO).digest()
KEY = DIGEST.hex().upper()


def frame(body):
    return struct.pack(">I", len(body)) + body


BITFIELD = frame(b"\x05\x80")
HELLO = frame(b"\x14\x00" + bencode({b"m": {b"ut_metadata": 3}, b"metadata_size": len(INFO)}))


@contextmanager
def serve(server):
    with server:
        thread = threading.Thread(target=server.serve_forever, args=(0.02,))
        thread.start()
        try:
            yield server.server_address[1]
        finally:
            server.shutdown()
            thread.join()


def check(args, case, root):
    announced = threading.Event()
    offered = threading.Event()
    requested = threading.Event()
    sent = threading.Event()
    release = threading.Event()
    connections = []
    errors = []
    baseline = args.expect_stall and case in ("compact", "short63")

    class Seed(socketserver.StreamRequestHandler):
        def handle(self):
            try:
                self.exchange()
            except Exception as exc:
                errors.append(exc)

        def exchange(self):
            self.connection.settimeout(10)
            handshake = self.rfile.read(68)
            assert len(handshake) == 68 and handshake[28:48] == DIGEST
            capability = bytes([0, 0, 0, 0, 0, 16, 0, 0])
            self.wfile.write(handshake[:20] + capability + DIGEST + b"-RV0001-123456789012")
            if case == "torrent":
                self.wfile.write(BITFIELD + frame(b"\x01"))
            extension_id = None
            while True:
                header = self.rfile.read(4)
                if not header:
                    return
                size, = struct.unpack(">I", header)
                assert size <= 65536
                msg = self.rfile.read(size)
                if msg[:1] == b"\x06":
                    assert case == "torrent" and struct.unpack(">III", msg[1:]) == (0, 0, len(DATA))
                    self.wfile.write(frame(b"\x07" + msg[1:9] + DATA))
                    sent.set()
                    return
                if case == "torrent":
                    continue
                if msg[:2] == b"\x14\x00":
                    extension_id = int(re.search(rb"11:ut_metadatai([0-9]+)e", msg)[1])
                    assert extension_id and not offered.is_set()
                    # Wait for the client's hello to separate negotiation from the BT handshake.
                    if case == "split":
                        self.wfile.write(BITFIELD[:-1])
                        time.sleep(0.1)
                        self.wfile.write(BITFIELD[-1:] + HELLO)
                    elif case in ("reverse", "silent"):
                        self.wfile.write(HELLO + BITFIELD)
                    elif case in ("short63", "full64"):
                        length = 63 if case == "short63" else 64
                        for n in range(16):
                            hello = frame(b"\x14\x00" + bencode({b"m": {b"ut_metadata": 3},
                                           b"metadata_size": len(INFO), b"v": b"P" * n}))
                            if len(BITFIELD + hello) == length:
                                break
                        assert len(BITFIELD + hello) == length
                        self.wfile.write(BITFIELD + hello)
                    else:
                        self.wfile.write(BITFIELD + HELLO)
                    connections.append(self.connection)
                    offered.set()
                elif msg[:2] == b"\x14\x03":
                    assert extension_id and b"8:msg_typei0e" in msg and b"5:piecei0e" in msg
                    requested.set()
                    if case == "silent":
                        release.wait(8)
                        return
                    reply = bencode({b"msg_type": 1, b"piece": 0, b"total_size": len(INFO)})
                    self.wfile.write(frame(bytes([20, extension_id]) + reply + INFO))
                    sent.set()
                    return

    class Tracker(BaseHTTPRequestHandler):
        def do_GET(self):
            announced.set()
            compact = socket.inet_aton(LOCAL) + struct.pack(">H", peer_port)
            body = bencode({b"interval": 1800, b"peers": compact})
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    with serve(socketserver.TCPServer((LOCAL, 0), Seed)) as peer_port, \
            serve(ThreadingHTTPServer((LOCAL, 0), Tracker)) as tracker_port, \
            reuse["daemon"](args, root, config=reuse["CONFIG"]) as rpc:
        tracker = f"http://{LOCAL}:{tracker_port}/announce"
        try:
            if case == "torrent":
                torrent = b"d8:announce" + bencode(tracker.encode()) + b"4:info" + INFO + b"e"
                rpc("load.raw_start_verbose", "", xmlrpc.client.Binary(torrent))
                reuse["wait_for"]("payload", lambda: rpc("d.complete", KEY))
                assert (root / "downloads" / "Case").read_bytes() == DATA
            else:
                target = root / "metadata"
                target.mkdir()
                rpc("load.start_verbose", "", "magnet:?xt=urn:btih:" + KEY + "&tr=" + quote(tracker, safe=""),
                    "d.directory_base.set=" + str(target), "d.custom.set=revival_metadata_only,1")
                assert offered.wait(8), errors
                if baseline:
                    assert not requested.wait(1), "baseline did not stall"
                    assert rpc("d.is_meta", KEY) and rpc("d.peers_connected", KEY)
                    assert rpc("d.name", KEY).endswith(".meta")
                    connections[0].sendall(frame(b""))
                assert requested.wait(6), errors
                if case == "silent":
                    time.sleep(0.25)
                    assert rpc("d.is_meta", KEY) and not sent.is_set()
                else:
                    reuse["wait_for"]("resolved", lambda: not rpc("d.is_meta", KEY)
                                      and rpc("d.revival_metadata_only", KEY))
                    assert rpc("d.name", KEY) == "Case"
                    assert not rpc("d.is_active", KEY) and not rpc("d.is_open", KEY)
                assert not (target / "Case").exists()
            assert announced.is_set() and (sent.is_set() or case == "silent")
        finally:
            release.set()
    assert not errors, errors
    return {"case": case, "metadata_request": requested.is_set(), "keepalive_injected": baseline,
            "result": {"silent": "pending", "torrent": "payload-ok"}.get(case, "name-resolved-paused")}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("rtorrent", "qemu", "target"):
        parser.add_argument(name, type=lambda s: Path(s).absolute())
    parser.add_argument("--lib", type=lambda s: Path(s).absolute())
    parser.add_argument("--expect-stall", action="store_true", help="probe the unpatched reader")
    args = parser.parse_args()
    args.trace = None
    with tempfile.TemporaryDirectory(prefix="rv-bep9-") as work:
        for case in ("compact", "short63", "full64", "split", "reverse", "silent", "torrent"):
            print(json.dumps(check(args, case, Path(work) / case), sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
