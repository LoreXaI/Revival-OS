#!/usr/bin/env python3
"""Qualify existing-data verification on the RC25 rTorrent ARM binaries."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, contextmanager
import errno
import fcntl
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mmap
import os
from pathlib import Path
import signal
import socket
import subprocess
import tempfile
import threading
import time
from urllib.parse import parse_qs, urlsplit
import xmlrpc.client


PIECE = 32 * 1024
CONFIG = Path(__file__).resolve().parents[3] / "buildroot/full-system/rtorrent.rc"


def bencode(value):
    if isinstance(value, int):
        return f"i{value}e".encode()
    if isinstance(value, bytes):
        return str(len(value)).encode() + b":" + value
    if isinstance(value, list):
        return b"l" + b"".join(map(bencode, value)) + b"e"
    return b"d" + b"".join(bencode(key) + bencode(value[key]) for key in sorted(value)) + b"e"


def metainfo(name, entries, revision=None, *, padding=(), tracker=b"http://127.0.0.1:1/announce"):
    payload = b"".join(contents for _, contents in entries)
    files = [{b"path": path.encode().split(b"/"), b"length": len(contents)} for path, contents in entries]
    for (path, _), file in zip(entries, files):
        if path in padding:
            file[b"attr"] = b"p"
    info = {b"name": name.encode(), b"files": files, b"piece length": PIECE,
            b"pieces": b"".join(hashlib.sha1(payload[i:i + PIECE]).digest() for i in range(0, len(payload), PIECE))}
    if revision:
        info[b"source"] = revision.encode()
    digest = hashlib.sha1(bencode(info)).hexdigest().upper()
    return digest, bencode({b"info": info, b"announce": tracker})


def sha_tree(root):
    files = {}
    for path in root.rglob("*"):
        if path.is_file():
            metadata = path.stat()
            files[str(path.relative_to(root))] = (
                metadata.st_mtime_ns, metadata.st_size, hashlib.sha256(path.read_bytes()).hexdigest()
            )
    return files


def invoke(control, method, *params):
    body = xmlrpc.client.dumps(params, methodname=method).encode()
    header = b"CONTENT_LENGTH\0" + str(len(body)).encode() + b"\0SCGI\0" + b"1\0"
    with socket.socket(socket.AF_UNIX) as peer:
        peer.settimeout(4)
        peer.connect(str(control))
        peer.sendall(str(len(header)).encode() + b":" + header + b"," + body)
        with peer.makefile("rb") as response:
            reply = response.read().split(b"\r\n\r\n", 1)[1]
    return xmlrpc.client.loads(reply)[0][0]


def wait_for(description, predicate):
    deadline = time.monotonic() + 12
    while time.monotonic() < deadline:
        try:
            if predicate():
                return
        except (OSError, xmlrpc.client.Fault):
            pass
        time.sleep(0.06)
    raise AssertionError(f"Timed out: {description}")


def arm_command(args):
    command = [str(args.qemu), "-cpu", "arm926", "-L", str(args.target)]
    if args.lib:
        command += ["-E", f"LD_LIBRARY_PATH={args.lib}"]
    return command


@contextmanager
def daemon(args, root, settings=(), config=None):
    control = root / "scgi.sock"
    (root / "session").mkdir(parents=True, exist_ok=True)
    (root / "downloads").mkdir(exist_ok=True)
    with socket.socket() as available:
        available.bind(("127.0.0.1", 0))
        port = available.getsockname()[1]
    command = arm_command(args)
    if args.trace:
        command += ["-strace"]
    command += ["-E", f"REVIVAL_TORRENT_SESSION={root / 'session'}", str(args.rtorrent), "-n"]
    if config:
        command += ["-O", f"import={config}"]
    command += ["-b", "127.0.0.1", "-d", str(root / "downloads"),
                "-s", str(root / "session"), "-O", "system.daemon.set=true",
                "-O", f"network.scgi.open_local={control}", "-O", "network.xmlrpc.dialect.set=i8",
                "-O", "network.xmlrpc.size_limit.set=1572864", "-O", f"network.port_range.set={port}-{port}",
                "-O", "network.port_random.set=no", "-O", "dht.mode.set=disable",
                "-O", "protocol.pex.set=no", "-O", "system.file.allocate.set=true"]
    for value in settings:
        command += ["-O", value]
    with (args.trace or (root / "rtorrent.log")).open("ab") as log:
        process = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT, umask=0o077)
        try:
            wait_for("native control socket", control.is_socket)
            def rpc(method, *params):
                return invoke(control, method, *params)

            rpc.pid = process.pid
            yield rpc
        except Exception:
            path = Path(log.name)
            with path.open("rb") as evidence:
                evidence.seek(max(0, path.stat().st_size - 4000))
                print(evidence.read().decode(errors="replace"))
            raise
        finally:
            if process.poll() is None:
                process.send_signal(signal.SIGINT)
            try:
                process.wait(timeout=8)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
        control.unlink(missing_ok=True)


def native_check(args, root):
    name = "Fixture"
    destination = root / "downloads" / name
    destination.mkdir(parents=True)
    entries = [("a-match", b"a" * PIECE), ("b-longer", b"b" * PIECE), ("c-shorter", b"c" * PIECE),
               ("d-missing", b"d" * PIECE), ("e-zero", b"")]
    digest, manifest = metainfo(name, entries)
    (destination / "a-match").write_bytes(entries[0][1])
    (destination / "b-longer").write_bytes(entries[1][1] + b"trailer")
    (destination / "c-shorter").write_bytes(entries[2][1][:-10])
    before = sha_tree(destination)

    with daemon(args, root) as rpc:
        rpc("load.raw_verbose", "", xmlrpc.client.Binary(manifest))
        wait_for("paused fixture", lambda: rpc("d.name", digest) == name)
        assert rpc("d.state", digest) == 0
        rpc("d.check_hash", digest)
        wait_for("verification completed", lambda: rpc("d.is_hash_checked", digest) == 1)
        assert rpc("d.is_active", digest) == rpc("d.state", digest) == 0
        assert rpc("d.chunks_hashed", digest) == rpc("d.size_chunks", digest) == 4
        assert rpc("d.completed_chunks", digest) == 2
        after = sha_tree(destination)
        if args.baseline_missing_created:
            assert after.pop("d-missing")[1:] == (0, hashlib.sha256(b"").hexdigest())
        assert after == before, after
        assert rpc("d.save_full_session", digest)
    print("PASS known RC25 empty file creation reproduced" if args.baseline_missing_created else
          "PASS verify-only leaves absent files absent and preserves oversized and short payloads")

    with daemon(args, root) as rpc:
        wait_for("restored verification", lambda: rpc("d.name", digest) == name)
        assert rpc("d.is_active", digest) == rpc("d.state", digest) == 0
        assert rpc("d.complete", digest) == 0
        for path, contents in entries[2:4]:
            (destination / path).write_bytes(contents)
        rpc("d.check_hash", digest)
        wait_for("restored payload verified", lambda: rpc("d.is_hash_checked", digest) and
                 rpc("d.completed_chunks", digest) == 4)
        rpc("d.start", digest)
        wait_for("seeding", lambda: rpc("d.complete", digest) and rpc("d.is_active", digest))
        assert (destination / "e-zero").is_file() and (destination / "e-zero").stat().st_size == 0
        assert (destination / "b-longer").read_bytes() == entries[1][1] + b"trailer"
    print("PASS native restart stays stopped and normal Start creates zero-length files")
    print("OBSERVED native seeding accepts a valid prefix without truncating trailing bytes")


def native_hold(args, root):
    destination = root / "downloads" / "Protected"
    destination.mkdir(parents=True)
    data = b"A" * PIECE
    (destination / "data").write_bytes(data)
    digest, manifest = metainfo("Protected", [("data", data)])
    with daemon(args, root, config=CONFIG) as rpc:
        rpc("load.raw_verbose", "", xmlrpc.client.Binary(manifest))
        wait_for("protected fixture", lambda: rpc("d.name", digest) == "Protected")
        rpc("d.custom.set", digest, "revival_hold", "1")
        rpc("d.check_hash", digest)
        wait_for("protected fixture checked", lambda: rpc("d.is_hash_checked", digest) == 1)
        for action in ("d.start", "d.try_start"):
            rpc(action, digest)
            assert rpc("d.state", digest) == rpc("d.is_active", digest) == 0
        assert rpc("d.save_full_session", digest)

    with daemon(args, root, config=CONFIG) as rpc:
        wait_for("persisted hold", lambda: rpc("d.custom", digest, "revival_hold") == "1")
        rpc("d.start", digest)
        rpc("scheduler.simple.update", digest)
        assert rpc("d.state", digest) == rpc("d.is_active", digest) == 0
        assert (destination / "data").read_bytes() == data
        rpc("d.custom.set", digest, "revival_hold", "")
        rpc("d.start", digest)
        wait_for("ordinary torrent can still start", lambda: rpc("d.is_active", digest) == 1)
    print("PASS persisted hold blocks native start, try_start and scheduler across restart")


def bridge_checks(args, root):
    from rtorrent_storage_fixture import admission_fixture, publish_storage

    compiler, xmlrpc, jansson = args.bridge_build
    name = "Collection"
    destination = root / "downloads" / name
    destination.mkdir(parents=True)
    bridge = root / "revival-torrents"
    source = Path(__file__).with_name("revival-torrents.cpp")
    subprocess.run([compiler, "-std=c++17", "-Wall", "-Wextra", "-Werror", "-O2",
                    "-D_FILE_OFFSET_BITS=64", "-include", admission_fixture(root),
                    f"-DCONTROL_UID={os.getuid()}", f"-DPEER_UID={os.getuid()}",
                    '-DJAIL_ROOT=""', f'-DDOWNLOAD_ROOT="{root}"', f'-DSOCKET_PATH="{root / "scgi.sock"}"',
                    f"-I{xmlrpc}/include", f"-I{jansson}/include", source, f"-L{xmlrpc}/lib",
                    f"-Wl,-rpath-link,{xmlrpc}/lib", "-lxmlrpc", "-lxmlrpc_util", "-ltorrent",
                    jansson / "lib/libjansson.a", "-o", bridge], check=True, timeout=60)

    def call(action, body=None, options=None, allowed=(0,)):
        command = arm_command(args) + [str(bridge), action]
        if options is not None:
            command.append(json.dumps(options))
        if isinstance(body, dict):
            body = json.dumps(body).encode()
        # The production admin broker passes its socket umask through execve.
        result = subprocess.run(command, input=body or b"", capture_output=True, timeout=10, umask=0o117)
        assert result.returncode in allowed, (action, result.returncode, result.stdout, result.stderr)
        return json.loads(result.stdout)

    def rows():
        report = call("list")
        assert report["summary"]["reuse_supported"]
        return {entry["hash"]: entry for entry in report["torrents"]}

    assert call("apply-magnet", allowed=(3,))["error"] == "storage_protection_active"
    publish_storage(root)
    pending = root / "storage/pending"
    pending.touch()
    assert call("prepare-magnet", allowed=(3,))["error"] == "storage_protection_active"
    pending.unlink()
    payload = [("shared", b"u" * PIECE), ("unchanged", b"v" * PIECE)]
    if args.automatic:
        cleanup_checks(args, root, call, rows)
        automatic_checks(args, root, call, rows, payload)
        background_magnet_check(args, root, call, rows, payload)
        automatic_magnet_check(args, root, call, rows, payload)
        removed_magnet_check(args, root, call, rows)
        forced_update_checks(args, root, call, rows, payload, explicit_standard=True)
        return
    legacy_magnet_directory(args, root, call, rows)
    magnet_checks(args, root, call, rows, payload)

    for path, contents in payload:
        (destination / path).write_bytes(contents)
    previous, first = metainfo(name, payload)
    replacement, second = metainfo(name, payload, "second")
    _, partial = metainfo(name, [payload[0], ("missing", b"w" * PIECE)], "partial")
    options = {"mode": "update", "directory": "", "previous": previous, "verify_only": True}
    before = sha_tree(destination)

    with daemon(args, root, config=CONFIG) as rpc:
        assert call("add-file", first)["hash"] == previous
        assert call("resume", {"hash": previous})["accepted"]
        wait_for("incumbent seeding", lambda: rpc("d.is_active", previous) == 1)
        assert call("inspect-file", second, options)["conflicts"] == [{"hash": previous, "name": name, "shared_files": 2}]
        assert call("inspect-file", partial, options)["conflicts"] == [{"hash": previous, "name": name, "shared_files": 1}]
        assert call("add-file", second, options)["hash"] == replacement
        wait_for("verification awaits confirmation", lambda: rows()[replacement].get("verification_ready"))
        assert not rows()[replacement]["active"]
        assert rows()[replacement]["verify_only"] and sha_tree(destination) == before
    print("PASS total and partial overlap, in-place verification and unchanged data")

    with daemon(args, root, config=CONFIG) as rpc:
        wait_for("both sessions restored", lambda: {previous, replacement} <= rows().keys())
        assert not rows()[replacement]["active"]
        refused = call("resume", {"hash": replacement}, allowed=(2, 3, 4))
        assert refused["error"] == "torrent_verification_pending"
        assert call("recheck", {"hash": replacement})["accepted"]
        wait_for("read-only verification restored after restart", lambda: rows()[replacement].get("verification_ready"))
        assert not rows()[replacement]["active"] and sha_tree(destination) == before
        assert call("resume", {"hash": replacement, "confirm_download": True})["accepted"]
        wait_for("new session seeding", lambda: rows()[replacement]["active"] and rows()[replacement]["complete"])
        wait_for("previous session superseded", lambda: rows()[previous]["superseded_by"] == replacement)
        assert not rows()[previous]["active"]
        assert call("remove", {"hash": previous})["accepted"]
        assert previous not in rows() and rows()[replacement]["active"] and sha_tree(destination) == before
    print("PASS restart, confirmation, superseded session and session-only removal")

    destination = root / "downloads" / "Interrupted"
    destination.mkdir()
    (destination / "shared").write_bytes(payload[0][1])
    previous, first = metainfo("Interrupted", payload[:1])
    replacement, second = metainfo("Interrupted", [payload[0], ("missing", b"p" * PIECE)])
    options.update(previous=previous)
    with daemon(args, root, config=CONFIG) as rpc:
        assert call("add-file", first)["hash"] == previous
        assert call("resume", {"hash": previous})["accepted"]
        wait_for("incumbent active before update", lambda: rpc("d.is_active", previous) == 1)
        assert call("add-file", second, options)["hash"] == replacement
        wait_for("verification with a missing file completes", lambda: rows()[replacement].get("verification_ready"))
        assert rows()[replacement]["done_bytes"] == PIECE
        assert not (destination / "missing").exists()
        assert not rows()[replacement]["active"]
        assert call("remove", {"hash": replacement})["accepted"]
        assert not rows()[previous]["protected_by"]
        assert call("resume", {"hash": previous})["accepted"]
        wait_for("prior session resumes after verify-only is canceled", lambda: rows()[previous]["active"])
        options["verify_only"] = False
        assert call("add-file", second, options)["hash"] == replacement
        wait_for("incomplete replacement owns files", lambda: rows()[previous]["protected_by"] == replacement
                 and rows()[replacement]["active"])
        assert call("stop", {"hash": replacement})["accepted"]
        assert not rows()[replacement]["complete"]

    with daemon(args, root, config=CONFIG) as rpc:
        wait_for("interrupted sessions restored", lambda: {previous, replacement} <= rows().keys())
        assert rows()[previous]["protected_by"] == replacement
        for info_hash in (previous, replacement):
            assert call("remove", {"hash": info_hash, "cleanup": True},
                        allowed=(4,))["error"] == "torrent_cleanup_unavailable"
        assert not rows()[replacement]["active"]
        rpc("d.start", previous)
        rpc("scheduler.simple.update", previous)
        assert rpc("d.is_active", previous) == 0
        refused = call("resume", {"hash": previous}, allowed=(2, 3, 4))
        assert refused["error"] == "torrent_session_protected"
        assert (destination / "shared").read_bytes() == payload[0][1]
    print("PASS interrupted update keeps prior session protected across restart")

    destination = root / "downloads" / "ExternalEdit"
    destination.mkdir()
    for path, contents in payload:
        (destination / path).write_bytes(contents)
    edited, manifest = metainfo("ExternalEdit", payload)
    options = {"mode": "reuse", "directory": "ExternalEdit", "verify_only": True}
    with daemon(args, root, config=CONFIG):
        assert call("add-file", manifest, options)["hash"] == edited
        wait_for("all data initially verified", lambda: rows()[edited]["verification_ready"] and
                 rows()[edited]["done_bytes"] == 2 * PIECE)
    (destination / "shared").write_bytes(b"e" * PIECE)
    edited_data = sha_tree(destination)
    with daemon(args, root, config=CONFIG):
        wait_for("edited data session restored", lambda: edited in rows())
        assert call("recheck", {"hash": edited})["accepted"]
        wait_for("changed piece detected", lambda: rows()[edited]["verification_ready"] and
                 rows()[edited]["done_bytes"] == PIECE)
        assert not rows()[edited]["active"] and sha_tree(destination) == edited_data
        assert call("resume", {"hash": edited, "confirm_download": True})["accepted"]
        wait_for("confirmed download starts", lambda: rows()[edited]["active"])
    print("PASS recheck detects an intervening edit and allows only an explicitly confirmed download")

    if args.extended:
        import_lock_checks(args, root, call, rows, payload)
        completion_checks(args, root, call, rows)
        forced_update_checks(args, root, call, rows, payload)
        prepared_magnet_checks(args, root, call, rows, payload)


def automatic_checks(args, root, call, rows, payload):
    automatic = {"mode": "auto", "verify_only": False}
    verify = automatic | {"verify_only": True}
    downloads = root / "downloads"
    original, fresh = metainfo("FreshAutomatic", payload)
    reusable, partial = metainfo("ReusableAutomatic", payload)
    reuse_target = downloads / "ReusableAutomatic"
    write_fixture(reuse_target, payload[:1])
    original_id, previous_manifest = metainfo("PossibleUpdate", payload[:1])
    second_id, second_manifest = metainfo("PossibleUpdate", payload[1:])
    replacement_id, replacement = metainfo("PossibleUpdate", payload, "next")
    separate_id, separate = metainfo("PossibleUpdate", payload, "separate")
    update_target = downloads / "PossibleUpdate"
    write_fixture(update_target, payload)

    with daemon(args, root, config=CONFIG) as rpc:
        summary = call("list")["summary"]
        assert summary["automatic_import_supported"] and not summary.get("incremental_policy_supported")
        preview = call("inspect-file", fresh, automatic)
        assert preview["plan"] == "new" and preview["hash"] == original and not preview["conflicts"]
        assert call("add-file", fresh, automatic)["hash"] == original
        wait_for("fresh automatic acquisition starts", lambda: rpc("d.is_active", original))
        assert rows()[original]["completion_policy"] == "standard"
        assert call("pause", {"hash": original})["accepted"]
        assert not rpc("d.state", original) and not rpc("d.is_active", original)
        assert call("inspect-file", fresh, automatic)["plan"] == "existing"
        existing = call("add-file", fresh, automatic)
        assert existing["existing"] and existing["hash"] == original
        assert not rpc("d.state", original) and not rpc("d.is_active", original)

        before = sha_tree(reuse_target)
        preview = call("inspect-file", partial, verify)
        assert preview["plan"] == "reuse" and preview["existing_files"] == 1
        review = call("add-file", partial, automatic)
        assert review["plan"] == "reuse" and review["review"] and not review["accepted"] and review["confirmation"]
        assert reusable not in rows() and sha_tree(reuse_target) == before
        initially_present = reuse_target / payload[0][0]
        now_present = reuse_target / payload[1][0]
        initially_present.replace(now_present)
        switched_files = sha_tree(reuse_target)
        switched = call("inspect-file", partial, automatic)
        assert switched["plan"] == "reuse" and switched["existing_files"] == review["existing_files"] == 1
        assert switched["confirmation"] != review["confirmation"]
        response = call("add-file", partial, automatic | {"confirmation": review["confirmation"]}, allowed=(4,))
        assert response["error"] == "torrent_import_review"
        assert reusable not in rows() and sha_tree(reuse_target) == switched_files
        now_present.replace(initially_present)
        assert call("add-file", partial, verify)["hash"] == reusable
        wait_for("automatic reuse completes without writing", lambda: rows()[reusable]["verification_ready"])
        assert not rows()[reusable]["active"] and rows()[reusable]["done_bytes"] == PIECE
        assert sha_tree(reuse_target) == before and not (reuse_target / payload[1][0]).exists()
        assert call("remove", {"hash": reusable})["accepted"]
        reuse_choice = call("inspect-file", partial, automatic)
        accepted = call("add-file", partial, automatic | {"confirmation": reuse_choice["confirmation"]})
        assert accepted["hash"] == reusable
        wait_for("the confirmed reuse starts with the existing piece", lambda: rpc("d.is_active", reusable)
                 and rpc("d.completed_chunks", reusable) == 1)
        assert Path(rows()[reusable]["directory"]) == reuse_target
        assert (reuse_target / payload[0][0]).read_bytes() == payload[0][1]
        assert call("remove", {"hash": reusable})["accepted"]

        before = sha_tree(update_target)
        assert call("add-file", previous_manifest)["hash"] == original_id
        assert call("resume", {"hash": original_id})["accepted"]
        wait_for("first owner of paths starts", lambda: rpc("d.is_active", original_id))
        preview = call("inspect-file", replacement, verify)
        assert preview["plan"] == "update" and preview["previous"] == original_id and preview["confirmation"]
        response = call("add-file", replacement, verify, allowed=(0, 2, 4))
        assert not response.get("accepted", False) and replacement_id not in rows()
        assert rpc("d.is_active", original_id) and sha_tree(update_target) == before

        stale = verify | {"previous": original_id, "confirmation": preview["confirmation"]}
        assert call("add-file", second_manifest)["hash"] == second_id
        assert call("resume", {"hash": second_id})["accepted"]
        wait_for("both existing owners start", lambda: rpc("d.is_active", second_id))
        ambiguous = call("inspect-file", replacement, verify)
        assert ambiguous["plan"] == "ambiguous"
        assert {row["hash"] for row in ambiguous["conflicts"]} == {original_id, second_id}
        unrelated = call("inspect-file", replacement, verify | {"previous": original}, allowed=(2, 4))
        assert unrelated["error"] == "torrent_import_review"
        response = call("add-file", replacement, stale, allowed=(0, 2, 4))
        assert response["error"] == "torrent_import_review" and replacement_id not in rows()
        assert rpc("d.is_active", original_id) and rpc("d.is_active", second_id)

        separate_options = automatic | {"separate": True}
        preview = call("inspect-file", separate, separate_options)
        separate_root = Path(preview["directory"])
        assert preview["plan"] == "new" and separate_root != update_target
        assert separate_root.is_relative_to(downloads) and not separate_root.is_relative_to(update_target)
        assert call("add-file", separate, separate_options)["hash"] == separate_id
        wait_for("separate download uses its own directory", lambda: rpc("d.is_active", separate_id))
        assert Path(rows()[separate_id]["directory"]) == separate_root
        assert rpc("d.is_active", original_id) and rpc("d.is_active", second_id)
        assert sha_tree(update_target) == before and call("remove", {"hash": separate_id})["accepted"]

        choice = verify | {"previous": original_id}
        confirmed = call("inspect-file", replacement, choice)
        assert confirmed["plan"] == "update" and confirmed["previous"] == original_id and confirmed["confirmation"]
        assert confirmed["confirmation"] != stale["confirmation"]
        assert call("add-file", replacement, choice | {"confirmation": confirmed["confirmation"]})["hash"] == replacement_id
        wait_for("chosen update verifies without a download", lambda: rows()[replacement_id]["verification_ready"])
        assert rows()[replacement_id]["completion_policy"] == "standard"
        assert all(rows()[owner]["protected_by"] == replacement_id and not rows()[owner]["active"]
                   for owner in (original_id, second_id))
        assert sha_tree(update_target) == before

        rpc("d.custom.set", original, "revival_completion", "incremental")
        assert rpc("d.save_full_session", original)

    with daemon(args, root, config=CONFIG) as rpc:
        restored = {original, original_id, second_id, replacement_id}
        wait_for("legacy and protected sessions restore", lambda: restored <= rows().keys())
        assert rows()[original]["completion_policy"] == "full"
        assert not rpc("d.is_active", original)
        for owner in (original_id, second_id):
            assert rows()[owner]["protected_by"] == replacement_id
            rpc("d.start", owner)
            rpc("scheduler.simple.update", owner)
            assert not rpc("d.is_active", owner) and not rpc("d.state", owner)
        assert call("remove", {"hash": replacement_id})["accepted"]
        assert all(not rows()[owner]["protected_by"] for owner in (original_id, second_id))
        assert sha_tree(update_target) == before
    print("PASS automatic new/reuse/existing, changed file set and owner confirmation, separate path and legacy Full")


def background_magnet_check(args, root, call, rows, payload):
    seed_root = root / "background-seed"
    command = arm_command(args) + [str(root / "revival-torrents"), "watch-magnets", str(root / "session")]
    with daemon(args, seed_root, config=CONFIG) as seed, daemon(args, root, config=CONFIG) as rpc:
        watcher = subprocess.Popen(command, umask=0o077)
        try:
            for name in ("Fresh", "Existing", "Custom"):
                write_fixture(seed_root / "downloads" / name, payload)
                digest, manifest = metainfo(name, payload)
                seed("load.raw_start", "", xmlrpc.client.Binary(manifest))
                wait_for("seed ready", lambda: seed("d.is_active", digest))
                uri = f"magnet:?xt=urn:btih:{digest}&tr=http%3A%2F%2F127.0.0.1%3A1%2Fannounce"
                request = {"magnet": uri, "mode": "auto", "start": True, "completion": "standard"}
                target = root / "downloads" / name
                if name == "Custom":
                    request.update(directory="Film/Caffè", completion="full")
                    target = root / "downloads" / request["directory"]
                if name == "Existing":
                    target.mkdir()
                    (target / payload[0][0]).write_bytes(b"keep")
                assert call("prepare-magnet", request)["hash"] == digest
                wait_for("lookup active", lambda: rpc("d.is_active", digest))
                peer = f"127.0.0.1:{seed('network.listen.port', '')}"
                rpc("add_peer", digest, peer)
                wait_for("resolved without browser", lambda: not rpc("d.is_meta", digest))
                if name == "Existing":
                    wait_for("intent consumed", lambda: not rpc("d.custom", digest, "revival_auto"))
                    assert rpc("d.revival_metadata_only", digest) and not rpc("d.state", digest)
                    review = call("apply-magnet", {"hash": digest, "start": True})
                    assert review["review"] and not review["accepted"] and review["completion"] == "standard"
                    assert (target / payload[0][0]).read_bytes() == b"keep"
                else:
                    wait_for("automatic start without browser", lambda: rpc("d.is_active", digest))
                    assert rows()[digest]["completion_policy"] == request["completion"]
                    rpc("add_peer", digest, peer)
                    wait_for("payload completed", lambda: rpc("d.complete", digest))
                    assert call("remove", {"hash": digest, "cleanup": True},
                                allowed=(4,))["error"] == "torrent_cleanup_unavailable"
                    assert all((target / path).read_bytes() == contents for path, contents in payload)
                assert watcher.poll() is None
                assert call("remove", {"hash": digest})["accepted"]
        finally:
            watcher.terminate()
            watcher.wait(timeout=5)
    print("PASS browser closed, new and custom downloads completed, existing data protected")


def automatic_magnet_check(args, root, call, rows, payload):
    name = "AutomaticMagnet"
    seed_root = root / "automatic-seed"
    target = root / "downloads" / name
    write_fixture(seed_root / "downloads" / name, payload)
    digest, manifest = metainfo(name, payload)
    uri = f"magnet:?xt=urn:btih:{digest}&tr=http%3A%2F%2F127.0.0.1%3A1%2Fannounce"
    request = {"magnet": uri, "mode": "auto"}
    with daemon(args, seed_root, config=CONFIG) as seed, daemon(args, root, config=CONFIG) as rpc:
        seed("load.raw_start", "", xmlrpc.client.Binary(manifest))
        wait_for("the automatic magnet seed is ready", lambda: seed("d.is_active", digest))
        assert call("prepare-magnet", request)["hash"] == digest
        wait_for("automatic magnet requests metadata", lambda: rpc("d.is_meta", digest))
        peer = f"127.0.0.1:{seed('network.listen.port', '')}"
        rpc("add_peer", digest, peer)
        wait_for("automatic magnet metadata ready", lambda: not rpc("d.is_meta", digest))
        assert rows()[digest]["metadata_only"] and not target.exists()
        options = {"hash": digest, "mode": "auto", "verify_only": False, "completion": "standard"}
        # A large manifest can occupy the daemon past the ordinary SCGI timeout.
        os.kill(rpc.pid, signal.SIGSTOP)
        resume_daemon = threading.Timer(4.5, os.kill, args=(rpc.pid, signal.SIGCONT))
        resume_daemon.start()
        try:
            preview = call("inspect-magnet", options)
        finally:
            resume_daemon.cancel()
            resume_daemon.join()
            os.kill(rpc.pid, signal.SIGCONT)
        assert preview["plan"] == "new" and preview["hash"] == digest
        assert preview["file_count"] == len(payload) and not preview["conflicts"]
        assert call("apply-magnet", options)["hash"] == digest
        wait_for("automatic magnet starts only after apply", lambda: rpc("d.is_active", digest))
        assert not rows()[digest]["metadata_only"] and Path(rows()[digest]["directory"]) == target
        assert not (root / "downloads" / f"Torrent-{digest}").exists()
        assert rows()[digest]["completion_policy"] == "standard"
        rpc("add_peer", digest, peer)
        wait_for("automatically installed magnet completes", lambda: rpc("d.complete", digest))
        assert all((target / path).read_bytes() == contents for path, contents in payload)
        assert call("pause", {"hash": digest})["accepted"]
        existing = call("prepare-magnet", request)
        assert existing["existing"] and existing["hash"] == digest
        assert not rpc("d.state", digest) and not rpc("d.is_active", digest)
    print("PASS a resolved magnet uses the automatic plan and preserves Standard")


def removed_magnet_check(args, root, call, rows):
    # No peer available for payload after admission. Paths can exist even
    # when zero payload bytes have been transferred and no session remains.
    name = "RemovedMagnet"
    entries = [(f"sample-{n:04d}", b"x" * 1024) for n in range(581)]
    digest, manifest = metainfo(name, entries)
    uri = f"magnet:?xt=urn:btih:{digest}&tr=http%3A%2F%2F127.0.0.1%3A1%2Fannounce"
    options = {"hash": digest, "mode": "auto", "verify_only": False, "completion": "standard"}
    seed_root = root / "removed-seed"
    target = root / "downloads" / name
    write_fixture(seed_root / "downloads" / name, entries)
    with daemon(args, seed_root, config=CONFIG) as seed, \
            daemon(args, root, settings=("system.file.allocate.set=0",), config=CONFIG) as rpc:
        seed("load.raw_start", "", xmlrpc.client.Binary(manifest))
        wait_for("seed ready", lambda: seed("d.is_active", digest))
        for attempt in range(2):
            assert call("prepare-magnet", {"magnet": uri, "mode": "auto"})["hash"] == digest
            wait_for("query active", lambda: rpc("d.is_active", digest))
            rpc("add_peer", digest, f"127.0.0.1:{seed('network.listen.port', '')}")
            wait_for("metadata ready", lambda: not rpc("d.is_meta", digest))
            assert rows()[digest]["metadata_only"]
            if not attempt:
                assert call("remove", {"hash": digest, "cleanup": True},
                            allowed=(4,))["error"] == "torrent_cleanup_unavailable"
                assert not target.exists()
                assert call("inspect-magnet", options)["existing_files"] == 0
                assert call("apply-magnet", options)["accepted"]
                wait_for("file list open", lambda: rpc("d.is_active", digest))
                assert rpc("d.down.total", digest) == 0 and rpc("d.completed_chunks", digest) == 0
                assert call("remove", {"hash": digest, "cleanup": True})["files"] == len(entries)
            else:
                review = call("apply-magnet", options)
                assert review["review"] and not review["accepted"] and review["plan"] == "reuse"
                assert review["existing_files"] == len(entries) and not review["conflicts"]
                assert not rpc("d.state", digest)
            before = sha_tree(target)
            assert len(before) == len(entries)
            assert call("remove", {"hash": digest})["accepted"]
            assert digest not in rows() and sha_tree(target) == before
            assert not (root / "downloads" / f"Torrent-{digest}").exists()
    print("PASS 581 local files after start with zero data, preserved on removal and detected on re-add")


def cleanup_checks(args, root, call, rows):
    entries = [(f"nested/sample-{i:04d}", b"x" * 1024) for i in range(581)]
    digest, manifest = metainfo("Cancel", entries)
    opt = {"mode": "auto", "verify_only": False, "completion": "standard"}
    cancel = {"hash": digest, "cleanup": True}
    folder = root / "downloads" / "Cancel"
    receipt = root / "session" / (digest + ".revival-created")
    with daemon(args, root, config=CONFIG) as rpc:
        assert call("add-file", manifest, opt)["accepted"]
        wait_for("ready to cancel", lambda: rpc("d.is_active", digest))
        assert not rpc("d.down.total", digest)
        assert call("list")["summary"]["cleanup_supported"]
        assert receipt.stat().st_size >= 40 + 581 * 20, receipt.stat().st_size
        before = sha_tree(folder)
        review = call("remove", cancel)
        assert review["files"] == 581 and review["kept"] == 0
        assert rpc("d.is_active", digest) and sha_tree(folder) == before
        confirmed = cancel | {"confirmation": review["confirmation"]}
        assert call("remove", cancel | {"confirmation": "0"*40}, allowed=(4,))["error"] == "torrent_cleanup_changed"
        assert call("remove", confirmed | {"path": "untrusted"}, allowed=(2,))["error"] == "invalid_request"
        pending = root / "storage/pending"
        pending.touch()
        assert call("remove", confirmed, allowed=(3,))["error"] == "storage_protection_active"
        pending.unlink()
        assert rpc("d.is_active", digest) and sha_tree(folder) == before
    with daemon(args, root, config=CONFIG) as rpc:
        assert call("remove", cancel) == review
        scratch = folder / (".revival-cancel-" + review["confirmation"])
        scratch.mkdir()
        (scratch / "foreign").write_bytes(b"keep")
        assert call("remove", confirmed, allowed=(4,))["error"] == "torrent_cleanup_partial"
        assert not rpc("d.is_active", digest) and (scratch / "foreign").read_bytes() == b"keep"
        (scratch / "foreign").unlink()
        scratch.rmdir()
        assert sha_tree(folder) == before
        assert call("remove", confirmed)["removed"] == 581
        assert digest not in rows() and not folder.exists() and not receipt.exists()
    print("PASS 581 files cancelled after daemon restart, storage veto and stale confirmation protected")

    with daemon(args, root, config=CONFIG) as rpc:
        folder.mkdir()
        (folder / "nested").mkdir()
        first, second, third = (folder / path for path, _ in entries[:3])
        first.write_bytes(b"existing")
        extra = folder / "unrelated"
        extra.write_bytes(b"unrelated")
        reuse = call("add-file", manifest, opt)
        assert reuse["review"] and reuse["existing_files"] == 1
        assert call("add-file", manifest, opt | {"confirmation": reuse["confirmation"]})["accepted"]
        wait_for("reuse open", lambda: rpc("d.is_active", digest))
        preview = call("remove", cancel)
        assert preview["files"] == 580 and preview["kept"] == 1
        assert call("stop", {"hash": digest})["accepted"]
        second.unlink()
        second.symlink_to(extra)
        assert call("remove", cancel, allowed=(4,))["error"] == "torrent_destination"
        second.unlink()
        os.link(extra, second)
        assert call("remove", cancel, allowed=(4,))["error"] == "torrent_destination"
        second.unlink()
        second.write_bytes(b"replacement")
        assert call("remove", cancel | {"confirmation": preview["confirmation"]}, allowed=(4,))["error"] == "torrent_cleanup_changed"
        assert third.exists()
        preview = call("remove", cancel)
        assert preview["files"] == 579 and preview["kept"] == 2
        raw = receipt.read_bytes()
        receipt.write_bytes(raw[:-1])
        assert call("remove", cancel, allowed=(4,))["error"] == "torrent_cleanup_unavailable"
        receipt.write_bytes(raw)
        assert call("remove", cancel | {"confirmation": preview["confirmation"]})["removed"] == 579
        assert digest not in rows() and not third.exists()
        assert first.read_bytes() == b"existing" and second.read_bytes() == b"replacement"
        assert extra.read_bytes() == b"unrelated" and len(sha_tree(folder)) == 3
    print("PASS reused, replaced and unrelated files retained, symlink, hardlink and torn receipt rejected")


def import_lock_checks(args, root, call, rows, payload):
    digest, manifest = metainfo("Concurrent", payload)
    options = {"mode": "new", "verify_only": False}
    synchronize = threading.Barrier(2)

    def competing_import():
        synchronize.wait(timeout=5)
        return call("add-file", manifest, options, allowed=(0, 4))

    with daemon(args, root, config=CONFIG):
        # The same advisory lock is used by HTTP helpers and queue mutations.
        lock_descriptor = os.open(root / "scgi.sock.import.lock", os.O_CREAT | os.O_RDONLY, 0o600)
        with os.fdopen(lock_descriptor, "rb") as import_lock:
            fcntl.flock(import_lock, fcntl.LOCK_EX)
            blocked = call("add-file", manifest, options, allowed=(4,))
            assert blocked["error"] == "torrent_import_busy", blocked
            assert digest not in rows()
        with ThreadPoolExecutor(max_workers=2) as workers:
            results = [workers.submit(competing_import) for _ in range(2)]
            replies = [job.result() for job in results]
        assert sum(reply.get("hash") == digest and reply.get("accepted", False) for reply in replies) == 1, replies
        assert all(reply.get("accepted") or reply.get("error") in
                   {"torrent_duplicate", "torrent_import_busy", "torrent_files_exist"} for reply in replies), replies
        assert call("remove", {"hash": digest})["accepted"]
        assert not list(root.glob("revival-import.*"))
    print("PASS locked operations reject contention and simultaneous uploads create one session")


def process_sample(pid):
    proc = Path("/proc") / str(pid)
    fields = (proc / "stat").read_text().rsplit(")", 1)[1].split()
    io = dict(line.split(": ", 1) for line in (proc / "io").read_text().splitlines())
    return {"wall": time.monotonic(),
            "cpu_s": (int(fields[11]) + int(fields[12])) / os.sysconf("SC_CLK_TCK"),
            "read_bytes": int(io["read_bytes"]), "write_bytes": int(io["write_bytes"])}


def record_policy_events(rpc):
    rpc("method.set_key", "", "event.download.hash_queued", "fixture_final",
        'branch="equal=d.hashing=,value=2","d.custom.set=fixture_completion,full"')


def completion_checks(args, root, call, rows):
    seed_root = root / "policy-seed"
    seed_downloads = seed_root / "downloads"
    dataset = [("one", b"x" * (PIECE * 254)), ("two", b"y" * (PIECE * 2))]
    cases = (
        ("Inherit", "new", "inherit", True),
        ("Standard", "new", "standard", False),
        ("Full", "new", "full", True),
        ("InPlace", "reuse", "full", True),
    )
    with daemon(args, seed_root, config=CONFIG) as seed, daemon(args, root, config=CONFIG) as rpc:
        assert rpc("pieces.hash.on_completion", "") == 1
        record_policy_events(rpc)
        peer = f"127.0.0.1:{seed('network.listen.port', '')}"
        for folder, mode, policy, expect_full in cases:
            seed_folder = seed_downloads / folder
            seed_folder.mkdir()
            for path, contents in dataset:
                (seed_folder / path).write_bytes(contents)
            digest, manifest = metainfo(folder, dataset)
            seed("load.raw_start", "", xmlrpc.client.Binary(manifest))
            wait_for("policy seed ready", lambda: seed("d.is_active", digest) and seed("d.complete", digest))
            target = root / "downloads" / folder
            options = {"mode": mode, "verify_only": mode == "reuse", "completion": policy}
            if mode == "reuse":
                target.mkdir()
                (target / dataset[0][0]).write_bytes(dataset[0][1])
                options["directory"] = folder
            before = process_sample(rpc.pid)
            assert call("add-file", manifest, options)["hash"] == digest
            assert rows()[digest]["completion_policy"] == policy
            if mode == "reuse":
                wait_for("partial reuse verified", lambda: rows()[digest]["verification_ready"])
                assert rpc("d.completed_bytes", digest) == len(dataset[0][1])
                assert not (target / dataset[1][0]).exists()
                assert not rows()[digest]["active"]
                assert call("resume", {"hash": digest, "confirm_download": True})["accepted"]
            wait_for("policy torrent active", lambda: rpc("d.is_active", digest))
            rpc("add_peer", digest, peer)
            rss = []

            def completed():
                fields = (Path("/proc") / str(rpc.pid) / "statm").read_text().split()
                rss.append(int(fields[1]) * os.sysconf("SC_PAGESIZE"))
                return rpc("d.complete", digest) and rpc("d.is_active", digest)

            wait_for("policy completes with verified data", completed)
            saw_full = rpc("d.custom", digest, "fixture_completion") == "full"
            assert saw_full == expect_full, (folder, saw_full, expect_full)
            if mode == "reuse":
                assert rpc("d.down.total", digest) == len(dataset[1][1])
            assert all((target / path).read_bytes() == contents for path, contents in dataset)
            after = process_sample(rpc.pid)
            print("QEMU loopback measurement", json.dumps({
                "mode": mode, "completion": policy, "full_recheck": saw_full,
                "payload_bytes": sum(len(contents) for _, contents in dataset),
                "downloaded_bytes": rpc("d.down.total", digest),
                "wall_s": round(after["wall"] - before["wall"], 3),
                "emulator_cpu_s": round(after["cpu_s"] - before["cpu_s"], 3),
                "host_process_read_bytes": after["read_bytes"] - before["read_bytes"],
                "host_process_write_bytes": after["write_bytes"] - before["write_bytes"],
                "largest_sampled_emulator_rss_bytes": max(rss)
            }, sort_keys=True))
            assert call("remove", {"hash": digest})["accepted"]

        bad_seed = seed_downloads / "AlteredSeed"
        bad_seed.mkdir()
        payload = [("one", b"x" * PIECE), ("two", b"y" * PIECE)]
        for path, contents in payload:
            (bad_seed / path).write_bytes(contents)
        digest, manifest = metainfo("AlteredSeed", payload)
        seed("load.raw_start", "", xmlrpc.client.Binary(manifest))
        wait_for("seed initially verified", lambda: seed("d.is_active", digest) and seed("d.complete", digest))
        (bad_seed / "one").write_bytes(b"z" + payload[0][1][1:])
        options = {"mode": "new", "verify_only": False, "completion": "standard"}
        assert call("add-file", manifest, options)["hash"] == digest
        wait_for("standard receiver starts", lambda: rpc("d.is_active", digest))
        rpc("add_peer", digest, peer)
        wait_for("receiver rejects changed piece from the controlled peer",
                 lambda: rpc("d.down.total", digest) >= 2 * PIECE and rpc("d.completed_chunks", digest) == 1)
        assert not rpc("d.complete", digest)
        assert rpc("d.custom", digest, "fixture_completion") == ""
        assert call("remove", {"hash": digest})["accepted"]
    print("PASS inherited, standard and full completion on a controlled loopback peer")
    print("PASS standard rejects an altered piece received from the loopback seeder")


def forced_update_checks(args, root, call, rows, payload, *, explicit_standard=False):
    name = "ForcedUpdate"
    seed_root = root / "forced-seed"
    seed_destination = seed_root / "downloads" / name
    seed_destination.mkdir(parents=True)
    for path, contents in payload:
        (seed_destination / path).write_bytes(contents)
    destination = root / "downloads" / name
    destination.mkdir()
    (destination / payload[0][0]).write_bytes(payload[0][1])
    previous, first = metainfo(name, payload[:1])
    replacement, second = metainfo(name, payload)
    options = {"mode": "auto" if explicit_standard else "update", "previous": previous,
               "verify_only": True, "completion": "standard"}
    expected_update = "standard" if explicit_standard else "full"
    companion_policy = "full" if explicit_standard else "standard"

    with daemon(args, root, config=CONFIG) as rpc:
        assert call("add-file", first)["hash"] == previous
        assert call("resume", {"hash": previous})["accepted"]
        wait_for("predecessor seeds before update", lambda: rpc("d.is_active", previous))
        if explicit_standard:
            preview = call("inspect-file", second, options)
            assert preview["plan"] == "update" and preview["confirmation"]
            options["confirmation"] = preview["confirmation"]
        assert call("add-file", second, options)["hash"] == replacement
        wait_for("replacement verifies without writes", lambda: rows()[replacement]["verification_ready"])
        assert rows()[replacement]["completion_policy"] == expected_update
        assert not (destination / payload[1][0]).exists()

    concurrent_name = "CoexistingStandard"
    concurrent, concurrent_manifest = metainfo(concurrent_name, payload, "coexistence")
    concurrent_seed = seed_destination.parent / concurrent_name
    concurrent_seed.mkdir()
    for path, contents in payload:
        (concurrent_seed / path).write_bytes(contents)

    with daemon(args, seed_root, config=CONFIG) as seed, daemon(args, root, config=CONFIG) as rpc:
        record_policy_events(rpc)
        seed("load.raw_start", "", xmlrpc.client.Binary(second))
        seed("load.raw_start", "", xmlrpc.client.Binary(concurrent_manifest))
        wait_for("both seeds active", lambda: seed("d.is_active", replacement) and seed("d.is_active", concurrent))
        wait_for("in-place policy and lock restored", lambda: replacement in rows() and previous in rows())
        assert rows()[replacement]["completion_policy"] == expected_update
        assert rows()[previous]["protected_by"] == replacement
        assert call("recheck", {"hash": replacement})["accepted"]
        wait_for("in-place recheck completes", lambda: rows()[replacement]["verification_ready"])
        assert call("resume", {"hash": replacement, "confirm_download": True})["accepted"]
        companion = {"mode": "new", "completion": companion_policy, "verify_only": False}
        assert call("add-file", concurrent_manifest, companion)["hash"] == concurrent
        wait_for("both torrents active", lambda: rpc("d.is_active", replacement) and rpc("d.is_active", concurrent))
        peer = f"127.0.0.1:{seed('network.listen.port', '')}"
        rpc("add_peer", concurrent, peer)
        rpc("add_peer", replacement, peer)
        wait_for("both concurrent torrents complete", lambda: rpc("d.complete", replacement) and
                 rpc("d.complete", concurrent))
        assert rpc("d.custom", concurrent, "fixture_completion") == ("full" if explicit_standard else "")
        assert rpc("d.custom", replacement, "fixture_completion") == ("" if explicit_standard else "full")
        assert not rpc("d.is_active", previous) and rows()[previous]["superseded_by"] == replacement
        assert all((destination / path).read_bytes() == contents for path, contents in payload)
    print("PASS Standard and Full remain per session across restart and concurrent in-place completion")


def prepared_magnet_checks(args, root, call, rows, payload):
    name = "PreparedMagnet"
    seed_root = root / "prepared-seed"
    seed_destination = seed_root / "downloads" / name
    seed_destination.mkdir(parents=True)
    for path, contents in payload:
        (seed_destination / path).write_bytes(contents)
    digest, manifest = metainfo(name, payload)
    uri = f"magnet:?xt=urn:btih:{digest}&tr=http%3A%2F%2F127.0.0.1%3A1%2Fannounce"
    downloads = root / "downloads"
    destination = downloads / name
    destination.mkdir()
    (destination / payload[0][0]).write_bytes(payload[0][1])
    prior_data = sha_tree(destination)
    prior_folders = set(downloads.iterdir())
    staging = downloads / f"Torrent-{digest}"
    options = {"hash": digest, "mode": "reuse", "directory": name, "verify_only": True, "completion": "full"}

    with daemon(args, root, config=CONFIG) as rpc:
        assert call("prepare-magnet", {"magnet": uri})["hash"] == digest
        wait_for("prepared magnet waits for metadata", lambda: rpc("d.is_meta", digest) == 1)
        assert rows()[digest]["metadata_only"] and rows()[digest]["metadata_pending"]
        assert staging.stat().st_mode & 0o777 == 0o700
        wait_for("active metadata lookup", lambda: rpc("d.is_active", digest))
        retry = {"hash": digest, "retry_metadata": True}
        assert call("resume", retry, allowed=(4,))["error"] == "torrent_verification_pending"
        rpc("d.close", digest)
        assert rpc("d.state", digest) and not rpc("d.is_open", digest)
        rpc("d.start", digest)
        assert not rpc("d.is_active", digest)
        assert call("resume", retry)["accepted"]
        wait_for("metadata lookup reopened", lambda: rpc("d.is_active", digest))
        assert rpc("d.is_meta", digest) and rpc("d.revival_metadata_only", digest)
        assert rpc("d.save_full_session", digest)

    with daemon(args, seed_root, config=CONFIG) as seed, daemon(args, root, config=CONFIG) as rpc:
        seed("load.raw_start", "", xmlrpc.client.Binary(manifest))
        wait_for("prepared magnet seed ready", lambda: seed("d.is_active", digest) and seed("d.complete", digest))
        wait_for("metadata request restored after restart", lambda: rpc("d.is_meta", digest))
        rpc("add_peer", digest, f"127.0.0.1:{seed('network.listen.port', '')}")
        wait_for("prepared magnet has metadata", lambda: rpc("d.is_meta", digest) == 0)
        assert rows()[digest]["metadata_only"] and not rows()[digest]["metadata_pending"]
        assert not rpc("d.is_active", digest) and not rpc("d.state", digest)
        assert call("resume", retry, allowed=(4,))["error"] == "torrent_verification_pending"
        assert rpc("d.down.total", digest) == 0
        assert sha_tree(destination) == prior_data and set(downloads.iterdir()) == prior_folders | {staging}
        assert {file.name.upper() for file in staging.iterdir()} == {f"{digest}.META"}
        inspection = call("inspect-magnet", options)
        assert inspection["file_count"] == len(payload) and inspection["existing_files"] == 1, inspection
        assert call("apply-magnet", options)["hash"] == digest
        assert not staging.exists()
        wait_for("magnet verifies reusable data", lambda: rows()[digest]["verification_ready"])
        assert sha_tree(destination) == prior_data and not rows()[digest]["active"]
        assert rows()[digest]["done_bytes"] == len(payload[0][1])
        assert call("resume", {"hash": digest}, allowed=(4,))["error"] == "torrent_verification_pending"
        assert call("resume", {"hash": digest, "confirm_download": True})["accepted"]
        wait_for("confirmed magnet begins data transfer", lambda: rpc("d.is_active", digest))
        rpc("add_peer", digest, f"127.0.0.1:{seed('network.listen.port', '')}")
        wait_for("updated magnet complete", lambda: rpc("d.complete", digest))
        assert all((destination / path).read_bytes() == contents for path, contents in payload)
    print("PASS magnet metadata-only through restart, reuse preview and explicit data confirmation")


def legacy_magnet_directory(args, root, call, rows):
    digest = "1234567890ABCDEF1234567890ABCDEF12345678"
    folder = root / "downloads" / f"Torrent-{digest}"
    link = f"magnet:?xt=urn:btih:{digest}&tr=http%3A%2F%2F127.0.0.1%3A1%2Fannounce"
    retry = {"hash": digest, "retry_metadata": True}
    with daemon(args, root, config=CONFIG) as rpc:
        folder.mkdir()
        folder.chmod(0o640)
        rpc("load.start_verbose", "", link, f"d.directory_base.set={folder}", "d.custom.set=revival_metadata_only,1")
        wait_for("legacy magnet cannot open .meta", lambda: rpc("d.hashing_failed", digest))
        item = rows()[digest]
        assert item["started"] and item["check_phase"] == "initial" and not item["checking"]
        assert not item["open"] and not item["active"]
        folder.chmod(0o700)
        sentinel = folder / "existing"
        sentinel.write_bytes(b"keep")
        folder.chmod(0o640)
        assert call("resume", retry, allowed=(4,))["error"] == "torrent_destination"
        assert folder.stat().st_mode & 0o777 == 0o640
        folder.chmod(0o700)
        assert sentinel.read_bytes() == b"keep"
        sentinel.unlink()
        folder.chmod(0o640)
        assert call("resume", retry)["accepted"]
        wait_for("metadata lookup after directory repair", lambda: rpc("d.is_active", digest))
        assert folder.stat().st_mode & 0o777 == 0o740
        assert rpc("d.is_meta", digest) and rpc("d.revival_metadata_only", digest)
        assert call("remove", {"hash": digest})["accepted"]
    print("PASS failed initial open, nonempty directory refused, owner traversal restored")


def magnet_checks(args, root, call, rows, payload):
    seed_root = root / "seed"
    seed_destination = seed_root / "downloads" / "Magnet"
    seed_destination.mkdir(parents=True)
    magnet, manifest = metainfo("Magnet", payload)
    for path, contents in payload:
        (seed_destination / path).write_bytes(contents)
    magnet_root = root / "downloads" / f"Torrent-{magnet}"
    link = f"magnet:?xt=urn:btih:{magnet}&tr=http%3A%2F%2F127.0.0.1%3A1%2Fannounce"

    with daemon(args, root, config=CONFIG) as rpc:
        assert call("add", {"magnet": link})["hash"] == magnet
        wait_for("isolated pending magnet", lambda: rows()[magnet]["metadata_pending"])
        assert Path(rows()[magnet]["directory"]) == magnet_root
        assert magnet_root.stat().st_mode & 0o777 == 0o700
        wait_for("magnet opened under broker umask", lambda: rpc("d.is_active", magnet))
        assert rpc("d.save_full_session", magnet)

    with daemon(args, seed_root, config=CONFIG) as seed, daemon(args, root, config=CONFIG) as rpc:
        seed("load.raw_start", "", xmlrpc.client.Binary(manifest))
        wait_for("direct loopback seeder ready", lambda: seed("d.is_active", magnet) and seed("d.complete", magnet))
        wait_for("pending magnet restored", lambda: rows().get(magnet, {}).get("metadata_pending"))
        assert call("resume", {"hash": magnet})["accepted"]
        rpc("add_peer", magnet, f"127.0.0.1:{seed('network.listen.port', '')}")
        wait_for("pending magnet resolves with the loopback seeder", lambda: magnet in rows() and
                 not rows()[magnet]["metadata_pending"])
        assert Path(rows()[magnet]["directory"]).is_relative_to(magnet_root), rows()[magnet]["directory"]
        assert call("remove", {"hash": magnet})["accepted"]
    print("PASS magnet metadata resolves within its isolated directory after restart")


@contextmanager
def loopback_tracker():
    completed = []
    lock = threading.Lock()
    peer_checks = {}
    retry_once = set()
    reply = bencode({b"interval": 180, b"peers": b""})

    class Tracker(BaseHTTPRequestHandler):
        def do_GET(self):
            query = parse_qs(urlsplit(self.path).query)
            port = query.get("port", [""])[0]
            response = reply
            with lock:
                if port in retry_once:
                    retry_once.remove(port)
                    response = bencode({b"failure reason": b"Temporary fixture failure"})
            if query.get("event") == ["completed"]:
                check = peer_checks.get(port)
                try:
                    state = check() if check else None
                except (OSError, ValueError, xmlrpc.client.Fault):
                    state = None
                with lock:
                    completed.append((port, state))
            self.send_response(200)
            self.send_header("Content-Length", str(len(response)))
            self.end_headers()
            self.wfile.write(response)

        def log_message(self, _format, *_args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Tracker) as server:
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}/announce".encode(), peer_checks, completed, retry_once
        finally:
            server.shutdown()
            thread.join(timeout=3)


def stat_signature(path):
    status = path.stat()
    return status.st_dev, status.st_ino, status.st_size, status.st_mtime_ns, status.st_ctime_ns


def completion_report(rpc, digest):
    return {key: rpc("d.revival_completion_" + key, digest)
            for key in ("mode", "bytes", "fallback")}


def adaptive_dataset():
    # Logical piece 5 crosses the first file, virtual padding, and the next
    # file. The last three pieces occupy a single file with a clipped tail.
    prefix = [("left", b"L" * (5 * PIECE + 137)), ("padding", b"\0" * 421),
              ("middle", b"M" * (3 * PIECE + 37)), ("cut", b"C" * (6 * PIECE + 349))]
    retained = 509 * PIECE - sum(len(data) for _, data in prefix)
    return prefix + [("reused", b"R" * retained), ("tail", b"T" * (3 * PIECE - 199))]


def write_fixture(root, entries, *, omit=()):
    root.mkdir(parents=True, exist_ok=True)
    for path, data in entries:
        if path not in omit:
            (root / path).write_bytes(data)


def register_completion_events(rpc):
    # These are recorded by rTorrent's native event loop. They survive
    # polling delays even when a small final reread ends between samples.
    record_policy_events(rpc)
    rpc("method.set_key", "", "event.download.finished", "fixture_finished",
        'branch="and=d.complete=,d.is_hash_checked=","d.custom.set=fixture_sent,verified","d.custom.set=fixture_sent,early"')
    rpc("method.set_key", "", "event.download.hash_final_failed", "fixture_final_failure",
        "d.custom.set=fixture_failed,hash_mismatch")
    rpc("method.set_key", "", "event.download.hash_failed", "fixture_read_failure",
        "d.custom.set=fixture_failed,read_error")


def assert_adaptive_oracle(root, entries, *, extras=None):
    extras = extras or {}
    assert not (root / "padding").exists(), "virtual padding appeared on disk"
    actual = [
        b"\0" * len(data) if path == "padding" else
        (root / path).read_bytes() for path, data in entries
    ]
    assert all(value == expected or value == expected + extras.get(path, b"")
               for value, (path, expected) in zip(actual, entries))
    # The independent oracle verifies every advertised byte, including mixed
    # pieces and the shortened final piece, using Python hashlib.
    observed = b"".join(value[:len(expected)] for value, (_, expected) in zip(actual, entries))
    declared = b"".join(expected for _, expected in entries)
    return all(hashlib.sha1(observed[i:i + PIECE]).digest() == hashlib.sha1(declared[i:i + PIECE]).digest()
               for i in range(0, len(declared), PIECE))


def adaptive_checks(args, root):
    entries = adaptive_dataset()
    total = sum(len(data) for _, data in entries)
    tail = len(entries[-1][1])
    assert (total - tail) * 100 > 99 * total
    seed_root = root / "seed"
    with loopback_tracker() as (tracker, peer_checks, announces, retry_once), daemon(args, seed_root, config=CONFIG) as seed:
        peer = f"127.0.0.1:{seed('network.listen.port', '')}"
        for case in ("incremental", "shortened", "external_write", "replacement", "truncation",
                     "mapped_write", "restart", "concurrent"):
            client_root = root / case
            name = "Collection"
            target = client_root / "downloads" / name
            digest, manifest = metainfo(name, entries, case, padding=("padding",), tracker=tracker)
            seed_name = "Seed" + case
            source = seed_root / "downloads" / seed_name
            write_fixture(source, entries, omit=("padding",))
            write_fixture(target, entries, omit=("padding", "tail"))
            seed("load.raw_start", "", xmlrpc.client.Binary(manifest), "d.directory_base.set=" + str(source))
            wait_for("the controlled seeder knows the entire fixture", lambda: seed("d.complete", digest)
                     and seed("d.is_active", digest))
            if case == "shortened":
                with (target / "cut").open("ab") as stream:
                    stream.write(b"unused bytes")

            with ExitStack() as stack:
                mapping = None
                changed = target / "middle"
                if case == "mapped_write":
                    mapped_file = stack.enter_context(changed.open("r+b"))
                    mapping = stack.enter_context(mmap.mmap(mapped_file.fileno(), 0, flags=mmap.MAP_SHARED,
                                                            prot=mmap.PROT_READ | mmap.PROT_WRITE))
                    mapping[0] = mapping[0]

                def load(client):
                    assert client("revival.incremental.available", "") == 1
                    policy = "d.custom.set=revival_completion,incremental"
                    if case == "incremental":
                        client("load.raw_verbose", "", xmlrpc.client.Binary(manifest), policy,
                               "d.custom.set=revival_hold,verify")
                        wait_for("verify-only session loaded", lambda: client("d.name", digest) == name)
                        client("d.check_hash", digest)
                        wait_for("verify-only checked 509 pieces",
                                 lambda: client("d.is_hash_checked", digest) and
                                 client("d.completed_chunks", digest) == 509)
                        assert not client("d.is_active", digest) and not (target / "tail").exists()
                        client("d.custom.set", digest, "revival_hold", "")
                        client("d.start", digest)
                    else:
                        client("load.raw_start", "", xmlrpc.client.Binary(manifest), policy)
                    wait_for("509 of 512 pieces reused before any peer data",
                             lambda: client("d.is_active", digest) and client("d.is_hash_checked", digest)
                             and client("d.completed_chunks", digest) == 509)
                    assert client("d.down.total", digest) == 0

                if case == "restart":
                    with daemon(args, client_root, config=CONFIG) as before_restart:
                        load(before_restart)
                        assert before_restart("d.save_full_session", digest)

                with daemon(args, client_root, config=CONFIG) as client:
                    if case == "restart":
                        wait_for("reused session active after restart", lambda: client("d.is_active", digest))
                        assert client("d.completed_chunks", digest) == 509
                    else:
                        baseline_start = process_sample(client.pid)
                        load(client)
                        baseline_end = process_sample(client.pid)
                    # Completion is sent only to trackers that previously announced successfully.
                    wait_for("controlled tracker registered the receiving session",
                             lambda: client("t.multicall", digest, "", "t.success_counter=")[0][0] > 0)
                    register_completion_events(client)
                    port = str(client("network.listen.port", ""))
                    peer_checks[port] = lambda: client("d.complete", digest)
                    # The stock scheduler queues completion after the final reread.
                    # After a transient failure the local tracker is due again in
                    # five seconds, instead of its normal ten-minute interval.
                    retry_once.add(port)
                    client("d.tracker_announce.force", digest)
                    wait_for("controlled tracker entered its retry interval",
                             lambda: client("t.multicall", digest, "", "t.failed_counter=")[0][0] == 1)
                    announcement_start = len(announces)
                    signature_before = stat_signature(changed)
                    if case == "external_write":
                        with changed.open("r+b") as stream:
                            stream.write(b"Z")
                    elif case == "replacement":
                        replaced = changed.with_name("replacement-file")
                        replaced.write_bytes(b"Z" + dict(entries)["middle"][1:])
                        replaced.replace(changed)
                    elif case == "truncation":
                        with changed.open("r+b") as stream:
                            stream.truncate(len(dict(entries)["middle"]) - 1)
                    elif mapping is not None:
                        mapping[0] = ord("Z")
                    signature_changed = signature_before != stat_signature(changed)
                    if case in ("external_write", "replacement", "truncation"):
                        assert signature_changed
                    start = process_sample(client.pid)
                    rss_samples = []
                    concurrent_hash = None
                    if case == "concurrent":
                        concurrent_hash, concurrent_manifest = metainfo("ConcurrentFull", entries, padding=("padding",))
                        write_fixture(seed_root / "downloads" / "ConcurrentFull", entries, omit=("padding",))
                        write_fixture(client_root / "downloads" / "ConcurrentFull", entries, omit=("padding", "tail"))
                        seed("load.raw_start", "", xmlrpc.client.Binary(concurrent_manifest))
                        wait_for("second controlled seed ready", lambda: seed("d.is_active", concurrent_hash))
                        client("load.raw_start", "", xmlrpc.client.Binary(concurrent_manifest),
                               "d.custom.set=revival_completion,full")
                        wait_for("concurrent final policy starts", lambda: client("d.is_active", concurrent_hash))
                        client("add_peer", concurrent_hash, peer)
                    client("add_peer", digest, peer)

                    def finalized():
                        fields = (Path("/proc") / str(client.pid) / "statm").read_text().split()
                        rss_samples.append(int(fields[1]) * os.sysconf("SC_PAGESIZE"))
                        return client("d.complete", digest) or client("d.custom", digest, "fixture_failed")

                    wait_for("completion or a native final hash failure", finalized)
                    end = process_sample(client.pid)
                    report = completion_report(client, digest)
                    assert report["mode"] in ("incremental", "full"), report
                    assert 0 < report["bytes"] <= total, report
                    known_unseen_write = case == "mapped_write" and not signature_changed
                    bad_payload = case in ("external_write", "replacement", "truncation") or (
                        case == "mapped_write" and signature_changed)
                    final_announce = [state for event_port, state in announces[announcement_start:] if event_port == port]
                    if bad_payload or known_unseen_write and not client("d.complete", digest):
                        assert not client("d.complete", digest)
                        assert not client("d.custom", digest, "fixture_sent") and not final_announce
                        assert client("d.custom", digest, "fixture_failed") in ("hash_mismatch", "read_error")
                        if case == "truncation":
                            assert changed.stat().st_size == len(dict(entries)["middle"]) - 1
                        else:
                            assert changed.read_bytes()[:1] == b"Z"
                    else:
                        wait_for("tracker receives completion after verification",
                                 lambda: any(event_port == port for event_port, _ in announces[announcement_start:]))
                        assert all(state == 1 for event_port, state in announces[announcement_start:] if event_port == port)
                        assert client("d.custom", digest, "fixture_sent") == "verified"
                        if not known_unseen_write:
                            assert assert_adaptive_oracle(target, entries, extras={"cut": b"unused bytes"})
                        else:
                            assert report["mode"] == "incremental" and (target / "middle").read_bytes()[:1] == b"Z"
                            print("OBSERVED experimental limitation: repeated MAP_SHARED write stayed invisible to metadata")
                    if case in ("incremental", "concurrent"):
                        assert report == {"mode": "incremental", "bytes": tail, "fallback": ""}, report
                    if case == "restart":
                        assert report == {"mode": "full", "bytes": total, "fallback": "baseline_missing"}, report
                    details = {"case": case, **report, "completed": bool(client("d.complete", digest)),
                               "initial_reused_bytes": total - tail, "total_bytes": total,
                               "external_signature_changed": signature_changed,
                               "emulator_cpu_s": round(end["cpu_s"] - start["cpu_s"], 3),
                               "wall_s": round(end["wall"] - start["wall"], 3),
                               "host_process_read_bytes": end["read_bytes"] - start["read_bytes"],
                               "host_process_write_bytes": end["write_bytes"] - start["write_bytes"],
                               "largest_sampled_emulator_rss_bytes": max(rss_samples)}
                    if case != "restart":
                        details["initial_emulator_cpu_s"] = round(baseline_end["cpu_s"] - baseline_start["cpu_s"], 3)
                        details["initial_wall_s"] = round(baseline_end["wall"] - baseline_start["wall"], 3)
                    if case == "shortened":
                        details["file_trailing_bytes_after_completion"] = (
                            (target / "cut").stat().st_size - len(dict(entries)["cut"]))
                    if concurrent_hash:
                        wait_for("companion completes its own full reread", lambda: client("d.complete", concurrent_hash))
                        details["companion"] = completion_report(client, concurrent_hash)
                        assert details["companion"] == {"mode": "full", "bytes": total, "fallback": ""}
                        assert client("d.custom", concurrent_hash, "fixture_sent") == "verified"
                        assert assert_adaptive_oracle(client_root / "downloads" / "ConcurrentFull", entries)
                        seed("d.erase", concurrent_hash)
                    print("QEMU incremental evidence", json.dumps(details, sort_keys=True))
                    peer_checks.pop(port)
                    seed("d.erase", digest)


def adaptive_enospc_check(args, root, limited):
    capacity = os.statvfs(limited)
    assert capacity.f_frsize * capacity.f_blocks == 262144 and not list(limited.iterdir()), limited
    probe = limited / "allocation-probe"
    with probe.open("xb") as file:
        try:
            os.posix_fallocate(file.fileno(), 0, 1048576)
        except OSError as error:
            assert error.errno == errno.ENOSPC
        else:
            raise AssertionError("isolated volume did not return ENOSPC")
    probe.unlink()
    entries = [("one", b"F" * 1048576)]
    name = "FullVolume"
    seed_root = root / "seed"
    write_fixture(seed_root / "downloads" / name, entries)
    with loopback_tracker() as (tracker, _, announces, _), daemon(args, seed_root, config=CONFIG) as seed, \
            daemon(args, root / "client", settings=("system.file.allocate.set=0",), config=CONFIG) as client:
        digest, manifest = metainfo(name, entries, tracker=tracker)
        seed("load.raw_start", "", xmlrpc.client.Binary(manifest))
        wait_for("disk-full seed ready", lambda: seed("d.is_active", digest))
        register_completion_events(client)
        client("load.raw_start", "", xmlrpc.client.Binary(manifest), "d.custom.set=revival_completion,incremental",
               f"d.directory_base.set={limited}")
        wait_for("disk-full receiver starts", lambda: client("d.is_active", digest))
        assert Path(client("d.directory", digest)) == limited
        client("add_peer", digest, f"127.0.0.1:{seed('network.listen.port', '')}")
        try:
            wait_for("receiver stops when the isolated volume is full", lambda: not client("d.is_active", digest) and
                     os.statvfs(limited).f_bavail == 0)
        except AssertionError as error:
            state = {key: client(key, digest) for key in ("d.complete", "d.is_active", "d.message", "d.completed_chunks")}
            raise AssertionError((state, os.statvfs(limited).f_bavail)) from error
        received_pieces = client("d.completed_chunks", digest)
        assert 0 < received_pieces < client("d.size_chunks", digest)
        assert not client("d.complete", digest)
        assert not announces and not client("d.custom", digest, "fixture_sent")
        print(f"PASS actual ENOSPC at {received_pieces} pieces leaves the torrent incomplete with no completion notification")


def adaptive_path_budget_check(args, root, *, expected_mode="incremental"):
    entries = [(f"file-{index:04d}", b"X") for index in range(3073)]
    entries.extend([("retained", b"R" * (2 * PIECE - len(entries))), ("tail", b"T" * PIECE)])
    total = sum(len(data) for _, data in entries)
    name = "PathBudget"
    digest, manifest = metainfo(name, entries)
    seed_root = root / "seed"
    client_root = root / "client"
    target = client_root.joinpath(*("root" + str(index) + "x" * 170 for index in range(4)))
    absolute_bytes = sum(len(os.fsencode(target / path)) for path, _ in entries)
    compact_bytes = len(os.fsencode(target)) + 1 + sum(len(os.fsencode(path)) for path, _ in entries)
    assert compact_bytes < 2 * 1024**2 < absolute_bytes
    write_fixture(seed_root / "downloads" / name, entries)
    write_fixture(target, entries, omit=("tail",))

    with daemon(args, seed_root, config=CONFIG) as seed, daemon(args, client_root, config=CONFIG) as client:
        seed("load.raw_start", "", xmlrpc.client.Binary(manifest))
        wait_for("path budget seed complete", lambda: seed("d.complete", digest) and seed("d.is_active", digest))
        client("load.raw_start", "", xmlrpc.client.Binary(manifest),
               "d.directory_base.set=" + str(target), "d.custom.set=revival_completion,incremental")
        wait_for("path budget initial verification", lambda: client("d.is_active", digest) and
                 client("d.completed_chunks", digest) == 2)
        assert client("d.down.total", digest) == 0
        client("add_peer", digest, f"127.0.0.1:{seed('network.listen.port', '')}")
        wait_for("path budget torrent complete", lambda: client("d.complete", digest))
        report = completion_report(client, digest)
        print("QEMU incremental path budget", json.dumps({**report, "files": len(entries),
              "absolute_path_bytes": absolute_bytes, "compact_path_bytes": compact_bytes}, sort_keys=True))
        expected = {"mode": expected_mode, "bytes": PIECE, "fallback": ""}
        if expected_mode == "full":
            expected.update(bytes=total, fallback="file_state")
        assert report == expected, report
        assert assert_adaptive_oracle(target, entries)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("rtorrent", "qemu", "target"):
        parser.add_argument(name, type=lambda path: Path(path).absolute())
    parser.add_argument("--lib", type=lambda path: Path(path).absolute())
    parser.add_argument("--trace", type=lambda path: Path(path).absolute())
    parser.add_argument("--baseline-missing-created", action="store_true", help="reproduce the old RC25 defect")
    parser.add_argument("--native-hold", action="store_true", help="qualify the candidate's scheduler configuration")
    parser.add_argument("--extended", action="store_true", help="qualify completion policy and prepared magnets")
    parser.add_argument("--automatic", action="store_true", help="qualify stable automatic import selection")
    parser.add_argument("--adaptive", action="store_true", help="qualify experimental incremental completion")
    parser.add_argument("--adaptive-paths", action="store_true", help="qualify incremental verification with long roots")
    parser.add_argument("--adaptive-enospc-dir", type=lambda path: Path(path).absolute(),
                        help="also qualify a disposable isolated 256-KiB mount")
    parser.add_argument("--bridge-build", nargs=3, metavar=("CXX", "XMLRPC", "JANSSON"),
                        type=lambda path: Path(path).absolute(), help="qualify Download Station integration")
    args = parser.parse_args()
    if args.automatic and not args.bridge_build:
        parser.error("--automatic requires --bridge-build")
    with tempfile.TemporaryDirectory(prefix="revival-reuse-") as temporary:
        root = Path(temporary)
        if not args.automatic:
            native_check(args, root / "verify")
        if args.native_hold:
            native_hold(args, root / "hold")
        if args.bridge_build:
            bridge_checks(args, root / "bridge")
        if args.adaptive:
            adaptive_checks(args, root / "adaptive")
        if args.adaptive_paths:
            adaptive_path_budget_check(args, root / "adaptive-paths")
        if args.adaptive_enospc_dir:
            adaptive_enospc_check(args, root / "adaptive-enospc", args.adaptive_enospc_dir)


if __name__ == "__main__":
    main()
