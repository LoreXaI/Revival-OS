#!/usr/bin/env python3
"""Exercise duplicate padding paths with two isolated ARM rTorrent peers."""

import argparse
from base64 import b32encode
from contextlib import contextmanager
import hashlib
from pathlib import Path
import socket
import subprocess
import tempfile
import time
import xmlrpc.client


def bencode(value):
    if isinstance(value, bytes):
        return str(len(value)).encode() + b":" + value
    if isinstance(value, int):
        return b"i%d" % value + b"e"
    if isinstance(value, list):
        return b"l" + b"".join(map(bencode, value)) + b"e"
    return b"d" + b"".join(bencode(key) + bencode(value[key]) for key in sorted(value)) + b"e"


def fixture(name, payloads, padding=True, piece_length=65536):
    files, pieces = [], []
    for index, payload in enumerate(payloads):
        pad_length = piece_length - len(payload)
        files.append({b"length": len(payload), b"path": [f"{index}.bin".encode()]})
        pad = {b"length": pad_length, b"path": [b".pad", str(pad_length).encode()]}
        if padding:
            pad[b"attr"] = b"p"
        files.append(pad)
        pieces.append(hashlib.sha1(payload + bytes(pad_length)).digest())
    info = {b"name": name.encode(), b"piece length": piece_length,
            b"files": files, b"pieces": b"".join(pieces)}
    torrent = bencode({b"announce": b"http://127.0.0.1:1/announce", b"info": info})
    return torrent, hashlib.sha1(bencode(info)).hexdigest().upper()


def wait_for(predicate, seconds=15):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.1)
    raise AssertionError("rTorrent state did not change")


def rpc(control, method, *args):
    body = xmlrpc.client.dumps(args, methodname=method).encode()
    env = b"CONTENT_LENGTH\0" + str(len(body)).encode() + b"\0SCGI\0" + b"1\0"
    with socket.socket(socket.AF_UNIX) as client:
        client.settimeout(4)
        client.connect(str(control))
        client.sendall(str(len(env)).encode() + b":" + env + b"," + body)
        with client.makefile("rb") as reader:
            packet = reader.read()
    return xmlrpc.client.loads(packet.partition(b"\r\n\r\n")[2])[0][0]


@contextmanager
def peer(args, directory, library, config=None):
    control = directory / "scgi"
    dest = directory / "payload"
    session = directory / "session"
    dest.mkdir(parents=True, exist_ok=True)
    session.mkdir(exist_ok=True)
    control.unlink(missing_ok=True)
    with socket.socket() as candidate:
        candidate.bind(("127.0.0.1", 0))
        port = candidate.getsockname()[1]
    command = [str(args.qemu), "-cpu", "arm926", "-L", str(args.root),
               "-E", f"LD_PRELOAD={library}", "-E", "REVIVAL_LIBTORRENT_CESA=1",
               str(args.root / "usr/bin/rtorrent"), "-n"]
    if config is not None:
        command.extend(("-O", f"import={config}"))
    command.extend(["-b", "127.0.0.1", "-d", str(dest),
               "-s", str(session), "-O", "system.daemon.set=true",
               "-O", f"network.scgi.open_local={control}", "-O", "network.xmlrpc.dialect.set=i8",
               "-O", f"network.port_range.set={port}-{port}", "-O", "network.port_random.set=no",
               "-O", "dht.mode.set=disable", "-O", "protocol.pex.set=no"])
    console = directory / "console.log"
    with console.open("ab") as output:
        daemon = subprocess.Popen(command, stdout=output, stderr=subprocess.STDOUT, umask=0o077)
        try:
            wait_for(lambda: control.is_socket() or daemon.poll() is not None)
            assert daemon.poll() is None, console.read_text()
            yield control, port, dest
        finally:
            if daemon.poll() is None:
                daemon.terminate()
                daemon.wait(timeout=10)


def add(control, torrent_file, digest):
    rpc(control, "load.normal", "", str(torrent_file))
    wait_for(lambda: digest in rpc(control, "download_list", ""))


def check_magnets(control):
    tracker = "&tr=http%3A%2F%2F127.0.0.1%3A1%2Fannounce"
    v2 = "urn:btmh:1220" + "1" * 64
    expected = []
    for label, encode in (("hex", bytes.hex), ("base32", lambda value: b32encode(value).decode()),
                          ("hybrid", bytes.hex)):
        digest = hashlib.sha1(label.encode()).digest()
        topic = "xt=urn:btih:" + encode(digest)
        if label == "hybrid":
            topic = "xt=" + v2 + "&" + topic
        rpc(control, "load.verbose", "", "magnet:?" + topic + tracker)
        expected.append(digest.hex().upper())
    wait_for(lambda: set(expected).issubset(rpc(control, "download_list", "")))
    assert all(rpc(control, "d.is_meta", digest) == 1 for digest in expected)

    truncated = hashlib.sha1(b"truncated").hexdigest()
    bad_topic = "magnet:?xt=urn:btih:" + truncated + tracker
    for uri in (bad_topic + "&dn", bad_topic + "&dn=%A", "magnet:?xt=" + v2 + tracker):
        rpc(control, "load.verbose", "", uri)
    sentinel = hashlib.sha1(b"after-invalid").hexdigest()
    rpc(control, "load.verbose", "", "magnet:?xt=urn:btih:" + sentinel + tracker)
    wait_for(lambda: sentinel.upper() in rpc(control, "download_list", ""))
    assert set(rpc(control, "download_list", "")) == set(expected + [sentinel.upper()])
    print("PASS native hex, Base32 and hybrid magnets, truncated and v2-only input rejected", flush=True)


def check_piece_budget(args, work, config):
    mib = 1024**2
    limit = 256 * mib
    piece_length = 4 * mib
    payloads = [bytes([index]) * (3 * mib) for index in range(80)]
    torrent, digest = fixture("large", payloads, piece_length=piece_length)
    torrent_file = work / "large.torrent"
    torrent_file.write_bytes(torrent)
    seeded = work / "large-seed/payload/large"
    seeded.mkdir(parents=True)
    for index, payload in enumerate(payloads):
        (seeded / f"{index}.bin").write_bytes(payload)

    with peer(args, work / "large-seed", args.library, config) as (seed, port, _):
        add(seed, torrent_file, digest)
        rpc(seed, "d.start", digest)
        wait_for(lambda: rpc(seed, "d.complete", digest) == 1, seconds=90)
        with peer(args, work / "large-receive", args.library, config) as (receive, _, data):
            for control in (seed, receive):
                assert rpc(control, "pieces.memory.max", "") == limit
            add(receive, torrent_file, digest)
            rpc(receive, "d.start", digest)
            wait_for(lambda: rpc(receive, "d.is_active", digest) == 1)
            rpc(receive, "add_peer", digest, f"127.0.0.1:{port}")
            peaks = {seed: 0, receive: 0}

            def transfer_complete():
                for control in peaks:
                    used = rpc(control, "pieces.memory.current", "")
                    assert used <= limit, used
                    peaks[control] = max(peaks[control], used)
                return rpc(receive, "d.complete", digest) == 1

            wait_for(transfer_complete, seconds=90)
            for index, payload in enumerate(payloads):
                assert (data / "large" / f"{index}.bin").read_bytes() == payload
            assert not (data / "large" / ".pad").exists()
            print(f"PASS {len(payloads) * piece_length // mib} MiB torrent with "
                  f"{piece_length // mib} MiB pieces under the {limit // mib} MiB mapping cap "
                  f"(sampled peaks: seed {peaks[seed] / mib:.0f} MiB, "
                  f"receiver {peaks[receive] / mib:.0f} MiB)", flush=True)

            for _ in range(8):
                rpc(receive, "d.check_hash", digest)
                wait_for(lambda: rpc(receive, "d.is_hash_checking", digest) == 1)
                rpc(receive, "d.pause", digest)
                assert rpc(receive, "d.is_hash_checking", digest) == 0
                assert rpc(receive, "download_list", "") == [digest]
            rpc(receive, "d.check_hash", digest)
            wait_for(lambda: rpc(receive, "d.is_hash_checked", digest) == 1, seconds=90)
            assert rpc(receive, "d.complete", digest) == 1
            print("PASS recheck cancellation keeps the control socket responsive and a new recheck verifies the payload",
                  flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("qemu", "root", "library"):
        parser.add_argument(name, type=lambda path: Path(path).resolve())
    parser.add_argument("--config", type=Path, default=Path(__file__).resolve().parents[3] / "buildroot/full-system/rtorrent.rc")
    args = parser.parse_args()
    payloads = [bytes([65 + index]) * 16384 for index in range(3)]
    with tempfile.TemporaryDirectory(prefix="rv-pad-", dir="/dev/shm") as directory:
        work = Path(directory)
        with peer(args, work / "magnets", args.library) as (control, _, _):
            check_magnets(control)
        torrent, digest = fixture("padding", payloads)
        torrent_file = work / "padding.torrent"
        torrent_file.write_bytes(torrent)

        baseline = args.root / "usr/lib/libtorrent.so.21.0.0"
        with peer(args, work / "seed", baseline) as (seed, _, _):
            add(seed, torrent_file, digest)
            rpc(seed, "d.start", digest)
            wait_for(lambda: rpc(seed, "d.hashing", digest) == 3)
            assert rpc(seed, "d.is_open", digest) == 0
            print("PASS baseline reproduces the closed torrent queued for verification", flush=True)

        seeded = work / "seed/payload/padding"
        seeded.mkdir(exist_ok=True)
        for index, payload in enumerate(payloads):
            (seeded / f"{index}.bin").write_bytes(payload)
        with peer(args, work / "seed", args.library) as (seed, port, seed_dir):
            wait_for(lambda: digest in rpc(seed, "download_list", ""))
            wait_for(lambda: rpc(seed, "d.complete", digest) == 1 and rpc(seed, "d.is_active", digest) == 1)
            assert not (seed_dir / "padding" / ".pad").exists()

            with peer(args, work / "receive", args.library) as (receive, _, data):
                add(receive, torrent_file, digest)
                rpc(receive, "d.start", digest)
                wait_for(lambda: rpc(receive, "d.is_active", digest) == 1)
                rpc(receive, "add_peer", digest, f"127.0.0.1:{port}")
                wait_for(lambda: rpc(receive, "d.complete", digest) == 1, seconds=30)
                for index, payload in enumerate(payloads):
                    assert (data / "padding" / f"{index}.bin").read_bytes() == payload
                assert not (data / "padding" / ".pad").exists()
                print("PASS original info hash, verified peer transfer, identical payload and no .pad on disk",
                      flush=True)

                invalid, invalid_digest = fixture("bad", payloads, padding=False)
                invalid_file = work / "bad.torrent"
                invalid_file.write_bytes(invalid)
                add(receive, invalid_file, invalid_digest)
                try:
                    rpc(receive, "d.open", invalid_digest)
                    raise AssertionError("duplicate paths of ordinary files were accepted")
                except xmlrpc.client.Fault as error:
                    assert "Duplicate filename found" in error.faultString, error
                assert rpc(receive, "d.is_open", invalid_digest) == 0
                print("PASS duplicate paths of ordinary files still rejected", flush=True)

            with peer(args, work / "receive", args.library) as (receive, _, data):
                wait_for(lambda: digest in rpc(receive, "download_list", ""))
                wait_for(lambda: rpc(receive, "d.complete", digest) == 1)
                rpc(receive, "d.check_hash", digest)
                wait_for(lambda: rpc(receive, "d.is_hash_checked", digest) == 1)
                assert rpc(receive, "d.complete", digest) == 1
                assert not (data / "padding" / ".pad").exists()
                print("PASS saved session, recheck after process restart and no .pad", flush=True)

        check_piece_budget(args, work, args.config.resolve())


if __name__ == "__main__":
    main()
