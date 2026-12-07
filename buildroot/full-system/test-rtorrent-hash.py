#!/usr/bin/env python3
"""Verify BitTorrent v1 piece hashes with the ARM package and qemu-arm.

The first piece spans three data files and an empty entry. A second fresh
session verifies that changing one byte across that boundary rejects piece 0.
"""

import argparse
import hashlib
from pathlib import Path
import re
import runpy
import signal
import subprocess
import tempfile
import time


BENCODE = runpy.run_path(str(Path(__file__).resolve().parents[2] / "cesa/src/fixture.py"))["bencode"]
PIECE_SIZE = 256 * 1024
FILE_SIZES = (65491, 0, 131077, 16 * 1024**2 + 101)
DIGEST_RECORD = re.compile(r"->hash_queue: Passing index:(\d+) to owner: ([0-9a-fA-F]{40})\.")
COMPLETE_RECORD = re.compile(r"->file_list: Done chunk: index:(\d+)\.")
CONFIG = '''system.daemon.set = true
network.port_open.set = no
dht.mode.set = disable
protocol.pex.set = no
trackers.use_udp.set = no
method.set_key = event.download.inserted, 1_send_scrape
directory.default.set = .
session.path.set = session
log.open_file = fixture,hash.log,storage_debug,torrent_info
load.verbose = fixture.torrent,"d.check_hash="
'''


def piece_digests(data, piece_size=PIECE_SIZE):
    return [hashlib.sha1(data[offset:offset + piece_size]).digest()
            for offset in range(0, len(data), piece_size)]


def verify_client(command, work, files, good_pieces, observed_pieces, *, piece_size=PIECE_SIZE, resume=False):
    payload = work / "piece-fixture"
    hash_log = work / "hash.log"
    if resume:
        if len(list((work / "session").glob("*.torrent.libtorrent_resume"))) != 1:
            raise ValueError("missing saved libTorrent resume state")
        hash_log.rename(work / "first-hash.log")
        config = CONFIG.replace('load.verbose = fixture.torrent,"d.check_hash="',
                                'method.set_key = event.download.inserted_session, fixture_rehash, "d.check_hash="')
    else:
        payload.mkdir()
        (work / "session").mkdir()
        fixture_files = []
        for index, data in enumerate(files):
            name = f"{index}.bin"
            (payload / name).write_bytes(data)
            fixture_files.append({b"length": len(data), b"path": [name.encode()]})
        info = {b"files": fixture_files, b"name": b"piece-fixture", b"piece length": piece_size,
                b"pieces": b"".join(good_pieces), b"private": 1}
        (work / "fixture.torrent").write_bytes(BENCODE({b"info": info, b"announce": b"http://127.0.0.1:1/announce"}))
        config = CONFIG
    (work / "fixture.rc").write_text(config)

    console_log = work / "process.log"
    with console_log.open("wb") as console, subprocess.Popen(
        command, cwd=work, stdin=subprocess.DEVNULL, stdout=console, stderr=subprocess.STDOUT,
    ) as child:
        try:
            deadline = time.monotonic() + 20
            while time.monotonic() < deadline and child.poll() is None:
                if hash_log.exists() and "->download_list: Hash done." in hash_log.read_text():
                    break
                time.sleep(0.05)
            else:
                detail = hash_log.read_text() if hash_log.exists() else console_log.read_text()
                raise RuntimeError(f"rTorrent did not finish hashing: {detail[-1200:]}")
            child.send_signal(signal.SIGINT)
            if child.wait(timeout=12) != 0:
                raise RuntimeError(f"rTorrent shutdown failed: {console_log.read_text()[-1200:]}")
        finally:
            if child.poll() is None:
                child.kill()
                child.wait()

    log = hash_log.read_text()
    actual = [(int(index), bytes.fromhex(value)) for index, value in DIGEST_RECORD.findall(log)]
    if sorted(actual) != list(enumerate(observed_pieces)):
        raise ValueError("rTorrent's piece digests diverged from the independent SHA-1 reference")
    accepted = sorted(int(index) for index in COMPLETE_RECORD.findall(log))
    expected = [index for index, (good, observed) in enumerate(zip(good_pieces, observed_pieces)) if good == observed]
    if accepted != expected or (work / "session/rtorrent.lock").exists():
        raise ValueError(f"unexpected piece acceptance or session exit: {accepted}")
    for index, data in enumerate(files):
        path = payload / f"{index}.bin"
        if path.read_bytes() != data:
            raise ValueError(f"rTorrent changed fixture contents: {path.name}")
    return len(accepted)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", type=lambda value: Path(value).resolve(strict=True))
    parser.add_argument("qemu", type=lambda value: Path(value).resolve(strict=True))
    args = parser.parse_args()
    command = [args.qemu, "-cpu", "arm926", "-L", args.target, "-U", "LD_PRELOAD", "-U", "LD_LIBRARY_PATH",
               args.target / "usr/bin/rtorrent", "-n", "-b", "127.0.0.1", "-O", "import=fixture.rc"]
    files = tuple(hashlib.shake_256(f"Revival piece fixture {index}".encode()).digest(length)
                  for index, length in enumerate(FILE_SIZES))
    good = piece_digests(b"".join(files))
    # A changed byte immediately after the empty and first nonempty file tests a cross-file piece.
    damaged = list(files)
    damaged[2] = bytes([files[2][0] ^ 1]) + files[2][1:]
    observed = piece_digests(b"".join(damaged))
    if [index for index, (good_piece, observed_piece) in enumerate(zip(good, observed))
            if good_piece != observed_piece] != [0]:
        raise ValueError("fixture must change exactly the first cross-file piece")

    with tempfile.TemporaryDirectory(prefix="revival-rtorrent-hash-") as directory:
        work = Path(directory)
        for name, inputs, digests in (("pristine", files, good), ("corrupt", damaged, observed)):
            case = work / name
            case.mkdir()
            accepted = verify_client(command, case, inputs, good, digests)
            print(f"PASS {name}: all {len(good)} digests matched, {accepted}/{len(good)} accepted")


if __name__ == "__main__":
    main()
