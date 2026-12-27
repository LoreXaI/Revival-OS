#!/usr/bin/env python3
"""Exercise the typed torrent controls using a real rTorrent daemon under ARM user QEMU."""

import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import tempfile
import time
import xmlrpc.client

from rtorrent_storage_fixture import admission_fixture, publish_storage

here = Path(__file__).resolve().parent
parser = argparse.ArgumentParser(description=__doc__)
for name in ("rtorrent", "compiler", "xmlrpc", "jansson", "qemu", "target"):
    parser.add_argument(name, type=lambda path: Path(path).absolute())
args = parser.parse_args()


def bencode(item):
    if isinstance(item, int):
        return f"i{item}e".encode()
    if isinstance(item, bytes):
        return f"{len(item)}:".encode() + item
    if isinstance(item, list):
        return b"l" + b"".join(bencode(value) for value in item) + b"e"
    if isinstance(item, dict):
        return b"d" + b"".join(bencode(k) + bencode(item[k]) for k in sorted(item)) + b"e"
    raise TypeError(item)


with tempfile.TemporaryDirectory(prefix="revival-rtorrent-web-") as work:
    root = Path(work)
    control = root / "scgi.sock"
    bridge = root / "revival-torrents"
    volume = root / "data"
    volume.mkdir()
    downloads = volume / "downloads"
    downloads.mkdir()
    session = root / "session"
    session.mkdir()
    subprocess.run([args.compiler, "-std=c++17", "-Wall", "-Wextra", "-Werror", "-O2",
                    "-D_FILE_OFFSET_BITS=64", "-include", admission_fixture(root),
                    f"-DCONTROL_UID={os.getuid()}", f"-DPEER_UID={os.getuid()}",
                    '-DJAIL_ROOT=""', f'-DDOWNLOAD_ROOT="{volume}"',
                    f'-DSOCKET_PATH="{control}"', f"-I{args.xmlrpc}/include",
                    f"-I{args.jansson}/include", here / "revival-torrents.cpp",
                    f"-L{args.xmlrpc}/lib", f"-Wl,-rpath-link,{args.xmlrpc}/lib",
                    "-lxmlrpc", "-lxmlrpc_util", "-ltorrent",
                    args.jansson / "lib/libjansson.a", "-o", bridge], check=True, timeout=30)
    publish_storage(root)
    arm = [str(args.qemu), "-cpu", "arm926", "-L", str(args.target), "-E",
           f"LD_LIBRARY_PATH={args.xmlrpc}/lib"]
    with socket.socket() as candidate:
        candidate.bind(("127.0.0.1", 0))
        port = candidate.getsockname()[1]
    daemon = subprocess.Popen(arm + [str(args.rtorrent), "-n", "-b", "127.0.0.1", "-d", str(downloads),
                                    "-s", str(session), "-O", "system.daemon.set=true",
                                    "-O", f"network.scgi.open_local={control}",
                                    "-O", "network.xmlrpc.dialect.set=i8",
                                    "-O", "network.xmlrpc.size_limit.set=1572864",
                                    "-O", f"log.open_file=fixture,{root / 'rtorrent.log'},torrent_error",
                                    "-O", f"network.port_range.set={port}-{port}", "-O", "network.port_random.set=no",
                                    "-O", "dht.mode.set=disable", "-O", "protocol.pex.set=no"],
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, umask=0o077)

    def call(action, body=None, expected=0, offset=None):
        if isinstance(body, dict):
            body = json.dumps(body).encode()
        command = arm + [str(bridge), action]
        if offset is not None:
            command.append(str(offset))
        result = subprocess.run(command, input=body or b"",
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=8)
        assert result.returncode == expected, (action, result.returncode, result.stdout, result.stderr)
        return json.loads(result.stdout)

    def wait_for(predicate):
        deadline = time.monotonic() + 12
        while time.monotonic() < deadline:
            if predicate():
                return
            time.sleep(0.12)
        raise AssertionError(("rTorrent state did not change", call("list")))

    def set_dht_mode(mode):
        # Test fixture only. Alter the daemon's report without initializing its
        # DHT engine, so a valid request can still be dropped after RPC success.
        body = xmlrpc.client.dumps(("", mode), methodname="dht.mode.set").encode()
        header = b"CONTENT_LENGTH\0" + str(len(body)).encode() + b"\0SCGI\0" + b"1\0"
        with socket.socket(socket.AF_UNIX) as connection:
            connection.settimeout(4)
            connection.connect(str(control))
            connection.sendall(str(len(header)).encode() + b":" + header + b"," + body)
            with connection.makefile("rb") as response:
                reply = response.read().split(b"\r\n\r\n", 1)[1]
        assert xmlrpc.client.loads(reply)[0] == (0,)

    try:
        wait_for(control.is_socket)
        assert control.stat().st_mode & 0o777 == 0o700
        empty = call("list")
        # A stock daemon and a daemon with the optional commands expose
        # different capabilities. Check the flags and the original counters.
        summary = empty["summary"]
        completion = summary.pop("completion_policy_supported")
        assert isinstance(completion, bool)
        assert isinstance(summary.pop("incremental_policy_supported"), bool)
        reuse = summary.pop("reuse_supported", False)
        assert isinstance(reuse, bool)
        if reuse:
            assert summary.pop("reuse_magnet_supported") is completion
        assert summary.pop("automatic_import_supported") is (reuse and completion)
        assert summary.pop("cleanup_supported") is True
        if "padding_sizes_supported" in summary:
            assert summary.pop("padding_sizes_supported") is True
        assert empty == {"torrents": [], "truncated": False, "next_offset": None,
                                "summary": {"total": 0, "active": 0, "download_bps": 0, "upload_bps": 0,
                                            "downloaded_bytes": 0, "uploaded_bytes": 0,
                                            "destination": str(downloads), "dht_nodes": None}}

        payload = b"Revival local file validation" * 8192
        path = downloads / "synthetic.bin"
        path.write_bytes(payload)
        piece_size = 32768
        info = {b"name": b"synthetic.bin", b"length": len(payload), b"piece length": piece_size,
                b"pieces": b"".join(hashlib.sha1(payload[i:i+piece_size]).digest()
                                   for i in range(0, len(payload), piece_size))}
        digest = hashlib.sha1(bencode(info)).hexdigest().upper()
        data = bencode({b"announce": b"http://private:secret@127.0.0.1:1/passkey/announce?k=credentials",
                        b"info": info})
        assert call("add-file", data) == {"accepted": True, "hash": digest}

        def item():
            return next((row for row in call("list")["torrents"] if row["hash"] == digest), {})

        assert item()["name"] == path.name
        assert item()["directory"] == str(downloads)
        assert not item()["started"]
        assert call("remove", {"hash": digest, "cleanup": True}, 4)["error"] == "torrent_cleanup_unavailable"
        duplicate = call("add-file", data, 4)
        assert duplicate["error"] == "torrent_duplicate" and duplicate["hash"] == digest
        assert call("peers", {"hash": digest})["peers"] == []
        assert call("list")["summary"]["total"] == 1
        details = call("files", {"hash": digest})
        assert details["files"][0]["path"] == path.name and details["files"][0]["index"] == 0
        assert details["hash"] == digest and details["next_offset"] is None
        assert call("files", {"hash": digest, "offset": 1})["files"] == []
        tracker = call("trackers", {"hash": digest})["trackers"][0]
        assert tracker["endpoint"] == "http://127.0.0.1:1"
        assert call("file-priority", {"hash": digest, "index": 1, "priority": 2}, 2)["error"] == "invalid_request"
        assert call("file-priority", {"hash": digest, "index": 0, "priority": 2})["accepted"]
        assert call("files", {"hash": digest})["files"][0]["priority"] == 2
        assert call("queue", {"hash": digest, "priority": 3})["accepted"]
        wait_for(lambda: item().get("priority") == 3)
        pending = root / "storage/pending"
        pending.touch()
        assert call("resume", {"hash": digest}, 3)["error"] == "storage_protection_active"
        assert not item()["started"]
        pending.unlink()
        assert call("resume", {"hash": digest})["accepted"]
        wait_for(lambda: item().get("active"))
        assert call("announce", {"hash": digest})["accepted"]
        assert call("pause", {"hash": digest})["accepted"]
        wait_for(lambda: not item().get("active"))
        assert call("recheck", {"hash": digest})["accepted"]
        wait_for(lambda: item().get("complete") and not item().get("checking"))
        completed = call("pieces", {"hash": digest})
        assert completed["total"] == (len(payload) + piece_size - 1) // piece_size
        assert completed["completed"] == completed["total"]
        assert sum(group["completed"] for group in completed["groups"]) == completed["total"]
        assert call("stop", {"hash": digest})["accepted"]
        assert not item()["active"] and not item()["open"]
        assert call("remove", {"hash": digest})["accepted"]
        wait_for(lambda: not item())
        assert path.read_bytes() == payload

        magnet = "0123456789abcdef0123456789abcdef01234567"
        tracker = "&tr=http%3A%2F%2F127.0.0.1%3A1%2Fannounce"
        assert call("add", {"magnet": f"magnet:?xt=urn:btih:{magnet}&dn=isolated" + tracker}) == {
            "accepted": True, "hash": magnet.upper()}
        def magnet_item():
            return next(row for row in call("list")["torrents"] if row["hash"] == magnet.upper())

        assert magnet_item()["metadata_pending"]
        wait_for(lambda: magnet_item()["started"] and magnet_item()["active"])
        assert call("pause", {"hash": magnet.upper()})["accepted"]
        wait_for(lambda: not magnet_item()["started"] and not magnet_item()["active"])
        assert magnet_item()["metadata_pending"]
        as_base32 = base64.b32encode(bytes.fromhex(magnet)).decode().lower()
        assert call("add", {"magnet": f"magnet:?xt=urn:btih:{as_base32}" + tracker},
                    4)["error"] == "torrent_duplicate"
        hybrid = "1234567890abcdef1234567890abcdef12345678"
        assert call("add", {"magnet": f"magnet:?xt=urn:btmh:1220{'1' * 64}&xt=urn:btih:{hybrid}" + tracker}) == {
            "accepted": True, "hash": hybrid.upper()}
        assert call("pause", {"hash": hybrid.upper()})["accepted"]
        assert call("add", {"magnet": f"magnet:?xt=urn:btmh:1220{'1' * 64}" + tracker},
                    2)["error"] == "torrent_unsupported"
        assert call("add", {"magnet": f"magnet:?xt=urn:btih:{'0' * 40}"}, 4)["error"] == "torrent_no_tracker"
        set_dht_mode("auto")
        dropped = call("add", {"magnet": f"magnet:?xt=urn:btih:{'0' * 40}"}, 4)
        assert dropped["error"] == "torrent_not_loaded" and dropped["hash"] == "0" * 40
        assert all(row["hash"] != dropped["hash"] for row in call("list")["torrents"])
        set_dht_mode("disable")
        assert call("add", {"magnet": f"magnet:?xt=urn:btih:{'0' * 40}&dn=%zz"},
                    2)["error"] == "invalid_request"
        downloads.rename(volume / "downloads-moved")
        try:
            assert call("add-file", data, 4)["error"] == "torrent_destination"
        finally:
            (volume / "downloads-moved").rename(downloads)
        multifile = {b"files": [{b"length": 1, b"path.utf-8": [b"fixture.txt"]},
                                {b"length": 0, b"path": [b"empty.txt"]}], b"name": b"multi",
                     b"piece length": 32768, b"pieces": hashlib.sha1(b"y").digest()}
        multifile_hash = hashlib.sha1(bencode(multifile)).hexdigest().upper()
        assert call("add-file", bencode({b"announce": b"http://127.0.0.1:1/announce", b"info": multifile,
                                         b"comment": b"x" * (600 * 1024)})) == {
            "accepted": True, "hash": multifile_hash}
        assert call("remove", {"hash": multifile_hash})["accepted"]
        large_count = 6000
        large_info = {
            b"files": [{b"length": 1, b"path": [f"file-{index:05d}.txt".encode()]}
                       for index in range(large_count)],
            b"name": b"large-file-table",
            b"piece length": piece_size,
            b"pieces": hashlib.sha1(bytes(large_count)).digest(),
        }
        large_hash = hashlib.sha1(bencode(large_info)).hexdigest().upper()
        large_torrent = bencode({b"announce": b"http://127.0.0.1:1/announce", b"info": large_info})
        assert call("add-file", large_torrent) == {"accepted": True, "hash": large_hash}
        first_page = call("files", {"hash": large_hash})
        assert [row["index"] for row in first_page["files"]] == list(range(32))
        assert first_page["next_offset"] == 32
        tail = call("files", {"hash": large_hash, "offset": large_count - 2})
        assert [row["index"] for row in tail["files"]] == [large_count - 2, large_count - 1]
        assert [row["path"] for row in tail["files"]] == ["file-05998.txt", "file-05999.txt"]
        assert not tail["truncated"] and tail["next_offset"] is None
        assert call("remove", {"hash": large_hash})["accepted"]
        assert all(not row["active"] for row in call("list")["torrents"])
        for suffix in range(33):
            magnet = f"{suffix:040x}"
            assert call("add", {"magnet": f"magnet:?xt=urn:btih:{magnet}"
                               "&tr=http%3A%2F%2F127.0.0.1%3A1%2Fannounce"})["accepted"]
        wait_for(lambda: call("list")["truncated"])
        hashes = set()
        offset = 0
        while offset is not None:
            page = call("list", offset=offset)
            assert page["summary"]["total"] == 35
            hashes.update(row["hash"] for row in page["torrents"])
            next_offset = page["next_offset"]
            assert (next_offset is not None) == page["truncated"]
            if next_offset is not None:
                assert offset < next_offset < 35
            offset = next_offset
        assert len(hashes) == 35
        assert call("list", expected=2, offset=-1)["error"] == "invalid_request"

        assert call("queue", {"hash": digest, "priority": 4}, 2)["error"] == "invalid_request"
        assert call("add", {"magnet": "not-a-magnet"}, 2)["error"] == "invalid_request"
        assert call("add-file", data + b"x", 2)["error"] == "invalid_request"
        assert call("add-file", bencode({b"info": {**info, b"pieces": b"x" * 20}}), 2)["error"] == "invalid_request"
        assert call("add-file", b"x" * (1024 * 1024 + 1), 2)["error"] == "invalid_request"
        assert call("resume", {"hash": digest}, 4)["error"] == "rtorrent_rejected"
        print("PASS ARM rTorrent SCGI list, paging, raw torrent, magnet, priority, peers, start/pause, hash check, keep files")
    finally:
        if daemon.poll() is None:
            daemon.send_signal(signal.SIGINT)
        try:
            log, _ = daemon.communicate(timeout=8)
        except subprocess.TimeoutExpired:
            daemon.kill()
            log, _ = daemon.communicate()
        if log:
            print(log.decode(errors="replace").strip())
        if (root / "rtorrent.log").exists():
            print((root / "rtorrent.log").read_text(), end="")
    assert call("list", expected=3)["error"] == "rtorrent_unavailable"
