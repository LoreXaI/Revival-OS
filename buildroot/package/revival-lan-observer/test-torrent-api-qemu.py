#!/usr/bin/env python3
"""Exercise owner sessions, certificates and real rTorrent RPC over HTTPS in an ARM snapshot."""

import argparse
import base64
from datetime import datetime, timezone
import hashlib
import http.cookies
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
from tempfile import TemporaryDirectory

import pexpect

HERE = Path(__file__).resolve().parent
FIXTURE = runpy.run_path(str(HERE / "test-image-qemu.py"))
shell, put_text, free_port = (FIXTURE[key] for key in ("shell", "put_text", "free_port"))
LAN = "10.0.2.15"
STATE = "/var/lib/revival-state"
WEB = STATE + "/observer"
SERVICE = "/etc/init.d/S53revival-rtorrent"
API = "/api/torrents"
CAP = 8 * 1024 * 1024


def bencode(value):
    if isinstance(value, int):
        return f"i{value}e".encode()
    if isinstance(value, bytes):
        return f"{len(value)}:".encode() + value
    if isinstance(value, list):
        return b"l" + b"".join(bencode(item) for item in value) + b"e"
    return b"d" + b"".join(bencode(key) + bencode(value[key]) for key in sorted(value)) + b"e"


def run(args, work):
    FIXTURE["issue_certificates"](work, administrator_test=True)
    ports = {8443: free_port(), 9443: free_port()}
    net = "user,id=lab,restrict=on," + ",".join(
        f"hostfwd=tcp:127.0.0.1:{host}-:{guest}" for guest, host in ports.items())
    tree = subprocess.check_output([args.dtc, "-q", "-I", "dtb", "-O", "dts", args.dtb], text=True)
    assert tree.count("\tchosen {") == 1 and "rng-seed" not in tree
    tree = tree.replace("\tchosen {", f"\tchosen {{\n\t\trng-seed = [{os.urandom(64).hex(' ')}];")
    dtb = work / "seeded.dtb"
    subprocess.run([args.dtc, "-q", "-I", "dts", "-O", "dtb", "-o", dtb, "-"], input=tree, text=True, check=True)
    cmd = ["-M", "versatilepb", "-cpu", "arm926", "-m", "256", "-nographic", "-no-reboot",
           "-audio", "none", "-monitor", "none", "-snapshot", "-kernel", str(args.kernel),
           "-dtb", str(dtb), "-drive", f"file={args.disk},if=scsi,format=raw",
           "-append", "console=ttyAMA0,115200 root=/dev/sda1 rootwait ro rootflags=noload init=/bin/sh panic=-1",
           "-netdev", net, "-device", "rtl8139,netdev=lab,romfile="]
    for name in ("member-a", "member-b"):
        path = work / name
        with path.open("xb") as raw:
            raw.truncate(32 * 1024**2)
        cmd.extend(("-drive", f"file={path},if=scsi,format=raw"))
    cert = work / "server-native.crt"
    headers = work / "headers"

    def api(path=API, *, payload=None, cookie=None, client=None, foreign=False, options=None):
        port = 9443 if client else 8443
        site = f"https://{LAN}:{port}"
        curl = ["curl", "--noproxy", "*", "-sS", "--max-time", "75", "--cacert", str(cert),
                "--connect-to", f"{LAN}:{port}:127.0.0.1:{ports[port]}",
                "-D", str(headers), "-w", "\n%{http_code}"]
        if client:
            curl += ["--cert", str(work / f"{client}.crt"), "--key", str(work / f"{client}.key")]
        if cookie:
            curl += ["--cookie", cookie]
        raw = isinstance(payload, bytes)
        if payload is not None:
            curl += ["-H", "Content-Type: " + ("application/octet-stream" if raw else "application/json"),
                     "-H", "X-Revival-Admin: 1", "-H", "Origin: " + ("https://other.invalid" if foreign else site),
                     "--data-binary", "@-"]
        if options is not None:
            curl += ["-H", "X-Revival-Torrent-Options: " + json.dumps(options, ensure_ascii=True)]
        data = payload if raw else json.dumps(payload).encode() if payload is not None else None
        response = subprocess.run([*curl, site + path], input=data, capture_output=True, timeout=80)
        if response.returncode:
            raise RuntimeError(response.stderr.decode(errors="replace"))
        body, _, code = response.stdout.rpartition(b"\n")
        return int(code), json.loads(body) if body.startswith(b"{") else {}

    with args.log.open("w") as log:
        guest = pexpect.spawn(str(args.qemu), cmd, timeout=50, encoding="utf-8", codec_errors="replace")
        guest.logfile_read = log
        try:
            guest.expect(r"# $")
            now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
            shell(guest, "mount -t proc proc /proc && mount -t sysfs sysfs /sys && mount -t tmpfs tmpfs /run && "
                  "mount -t tmpfs -o mode=1777,nosuid,nodev tmpfs /tmp && "
                  "ip link set lo up && ip link set eth0 up && "
                  f"ip addr add {LAN}/24 dev eth0 && (umask 077; printf 'eth0 {LAN} dhcp\n' >/run/interface) && "
                  f"/usr/sbin/revival-state start && date -u -s '{now}' && "
                  "/etc/init.d/S36revival-accounts start")
            shell(guest, f"revival-web-provision initial {LAN} 10.0.2.2/32")
            put_text(guest, f"{WEB}/client-ca.crt", (work / "ca.crt").read_text())
            fingerprint = subprocess.check_output(["openssl", "x509", "-in", work / "client.crt",
                                                   "-noout", "-sha256", "-fingerprint"], text=True)
            put_text(guest, f"{WEB}/admin-client.sha256", fingerprint.split("=", 1)[1].strip().replace(":", "").lower() + "\n")
            shell(guest, f"chmod 0600 {WEB}/client-ca.crt {WEB}/admin-client.sha256 && "
                  f"revival-web-provision existing {LAN} 10.0.2.2/32 8443 9443")
            pem = re.search(r"-----BEGIN CERTIFICATE-----.+?-----END CERTIFICATE-----",
                            shell(guest, f"cat {WEB}/server.crt"), re.S)
            assert pem
            cert.write_text(pem.group() + "\n")
            shell(guest, f"/usr/sbin/revival-observer {LAN} --state >/run/observer.log 2>&1 & echo $! >/run/observer.pid")
            bound = (
                "awk '$4==\"0A\" && $2==\"0F02000A:20FB\" {native=1} "
                "$4==\"0A\" && $2==\"0F02000A:24E3\" {mtls=1} END {exit !(native && mtls)}' /proc/net/tcp")
            try:
                shell(guest, f"for i in 1 2 3 4 5; do {bound} && break; sleep 1; done; {bound}")
            except RuntimeError:
                print(shell(guest, "cat /run/observer.log"))
                raise

            assert api()[0] in (401, 403)
            assert api(client="observer")[0] == 403
            assert api(API + "?action=network-status")[0] in (401, 403)
            assert api(API + "?action=network-status", client="observer")[0] == 403
            assert api(client="client")[0] == 503
            assert api("/api/session?action=login", payload={"username": "admin", "password": "admin"})[0] == 200
            jar = http.cookies.SimpleCookie()
            matched = re.search(r"^Set-Cookie: (.*)$", headers.read_text(), re.M | re.I)
            assert matched
            jar.load(matched[1])
            token = jar["__Host-revival-session"]
            cookie = f"{token.key}={token.value}"

            # The ARM guest has no Kirkwood PIC. Simulate only its thermal
            # readiness signal in the snapshot while exercising the real MD gate.
            put_text(guest, "/run/thermal-fixture", '#!/bin/sh\n[ "$#:$1" = "1:ready" ]\n')
            shell(guest, "chmod 0755 /run/thermal-fixture && mount --bind /run/thermal-fixture /usr/sbin/revival-thermal")
            shell(guest, "mdadm --create /dev/md0 --metadata=1.0 --level=1 --raid-devices=2 --assume-clean --run /dev/sdb /dev/sdc && "
                  "mkfs.ext4 -q /dev/md0 && mount -o errors=remount-ro /dev/md0 /srv/revival/data && "
                  "mkdir /srv/revival/data/torrents && "
                  "chown 1000:1000 /srv/revival/data/torrents && printf 'fixture torrent data' >/srv/revival/data/torrents/synthetic && "
                  "array=$(mdadm --detail --export /dev/md0 | sed -n 's/^MD_UUID=//p') && "
                  "fs=$(blkid /dev/md0 | cut -d '\"' -f2) && "
                  f"(umask 077; printf '%s %s torrents\n' \"$array\" \"$fs\" >{STATE}/rtorrent-raid; "
                  f"printf 'enable\n' >{STATE}/rtorrent-autostart) && "
                  "sequence=$(cat /sys/class/block/md0/diskseq) && device=$(cat /sys/class/block/md0/dev) && "
                  "mount_id=$(awk '$5==\"/srv/revival/data\" {print $1}' /proc/self/mountinfo) && "
                  "printf '%s %s %s %s %s\n' \"$sequence\" \"$device\" \"$array\" \"$fs\" \"$mount_id\" "
                  f">/run/revival-raid-write.owner")
            try:
                shell(guest, f"{SERVICE} start")
            except RuntimeError:
                shell(guest, "timeout 5 sh -x /usr/sbin/revival-rtorrent managed || true")
                raise
            empty = {"torrents": [], "truncated": False, "next_offset": None,
                     "summary": {"total": 0, "active": 0, "download_bps": 0, "upload_bps": 0,
                                 "downloaded_bytes": 0, "uploaded_bytes": 0,
                                 "destination": "/srv/revival/data/torrents", "dht_nodes": None}}

            def expect_empty(**caller):
                status, response = api(**caller)
                assert status == 200 and response["torrents"] == [], (status, response)
                assert all(response["summary"][key] == value for key, value in empty["summary"].items()), response
                assert response["summary"]["reuse_supported"] is True, response
                assert response["summary"]["reuse_magnet_supported"] is True, response
                assert response["summary"]["completion_policy_supported"] is True, response
                if args.incremental:
                    assert response["summary"]["incremental_policy_supported"] is True, response
                if args.automatic:
                    assert response["summary"]["automatic_import_supported"] is True, response
                    assert response["summary"]["incremental_policy_supported"] is False, response

            expect_empty(cookie=cookie)
            status, diagnostic = api(API + "?action=network-status", cookie=cookie)
            assert status == 200 and diagnostic["running"] and diagnostic["peer_tcp"], diagnostic
            assert diagnostic["dht"]["state"] == "disabled", diagnostic
            assert diagnostic["scgi"]["state"] == "local-socket", diagnostic
            assert diagnostic["wan"]["tcp"] == diagnostic["wan"]["udp"] == "not-verified", diagnostic
            crypto = API + "?action=crypto-status"
            assert api(crypto)[0] in (401, 403)
            state, crypto_status = api(crypto, cookie=cookie)
            assert state == 200 and crypto_status["running"] is True, (state, crypto_status)
            assert crypto_status["driver_available"] is False and isinstance(crypto_status["requested"], bool)
            assert api(crypto, client="client") == (200, crypto_status)
            status, end = api(API + "?offset=1000000", client="client")
            assert status == 200 and end["torrents"] == [] and end["summary"]["total"] == 0
            assert api(API + "?offset=1000001", client="client")[0] == 400
            assert api(API + "?action=add-file", client="client", payload=b"invalid", foreign=True)[0] == 403
            assert api(API + "?action=add-file", client="observer", payload=b"invalid")[0] == 403
            invalid = api(API + "?action=add-file", cookie=cookie, payload=b"not mdf")
            assert invalid[0] == 400 and invalid[1]["error"] == "invalid_request", invalid
            oversized = api(API + "?action=add-file", cookie=cookie, payload=b"x" * (CAP + 1))
            assert oversized[0] == 413 and oversized[1]["error"] == "upload_too_large", oversized
            assert api(API + "?action=recheck", cookie=cookie, payload={"hash": "x" * 3070})[0] == 400
            assert api("/api/config?domain=system&action=validate", cookie=cookie,
                       payload={"x": "y" * 1048576})[0] == 413

            payload = b"fixture torrent data"
            info = {b"name": b"synthetic", b"length": len(payload), b"piece length": 16384,
                    b"pieces": hashlib.sha1(payload).digest()}
            data = {b"info": info, b"announce": b"http://127.0.0.1:1/announce", b"comment": b""}
            compact_torrent = bencode(data)
            data[b"comment"] = b"x" * (CAP - len(bencode(data)) - (len(str(CAP)) - 1))
            torrent = bencode(data)
            assert len(torrent) == CAP
            digest = hashlib.sha1(bencode(info)).hexdigest().upper()
            options = {"mode": "reuse", "verify_only": True}
            inspect = API + "?action=inspect-file"
            assert api(inspect, payload=compact_torrent, options=options)[0] in (401, 403)
            assert api(inspect, cookie=cookie, payload=compact_torrent, options=options, foreign=True)[0] == 403
            assert api(inspect, cookie=cookie, payload=compact_torrent,
                       options={**options, "directory": "../../etc"})[0] in (400, 409)
            assert api(inspect, cookie=cookie, payload=compact_torrent,
                       options={**options, "directory": "x" * 1024})[0] == 400
            status, preview = api(inspect, cookie=cookie, payload=compact_torrent, options=options)
            assert status == 200 and preview["name"] == "synthetic" and preview["size_bytes"] == len(payload), (status, preview)
            assert preview["file_count"] == 1 and preview["conflicts"] == []
            expect_empty(cookie=cookie)
            status, added = api(API + "?action=add-file", cookie=cookie, payload=torrent)
            if status != 200:
                shell(guest, "cat /run/observer.log; logread 2>/dev/null | tail -20 || :")
            assert status == 200 and added["accepted"] and added["hash"] == digest, (status, added)
            status, response = api(client="client")
            assert status == 200
            assert response["torrents"][0]["hash"] == digest
            assert response["summary"]["total"] == 1
            duplicate = api(API + "?action=add-file", cookie=cookie, payload=compact_torrent)
            assert duplicate[0] == 409 and duplicate[1]["error"] == "torrent_duplicate" and duplicate[1]["hash"] == digest
            assert api(API + "?action=peers", client="client", payload={"hash": digest})[1]["peers"] == []
            files = api(API + "?action=files", cookie=cookie, payload={"hash": digest})
            assert files[0] == 200 and files[1]["files"][0]["path"] == "synthetic", files
            trackers = api(API + "?action=trackers", cookie=cookie, payload={"hash": digest})
            assert trackers[0] == 200 and trackers[1]["trackers"][0]["endpoint"] == "http://127.0.0.1:1", trackers
            pieces = api(API + "?action=pieces", cookie=cookie, payload={"hash": digest})
            assert pieces[0] == 200 and pieces[1]["total"] == 1, pieces
            assert api(API + "?action=file-priority", cookie=cookie, payload={"hash": digest, "index": 0, "priority": 2})[0] == 200
            assert api(API + "?action=announce", cookie=cookie, payload={"hash": digest})[0] == 200
            assert api(API + "?action=stop", cookie=cookie, payload={"hash": digest})[0] == 200
            assert api(API + "?action=queue", cookie=cookie, payload={"hash": digest, "priority": 3})[0] == 200
            assert api(API + "?action=remove", client="client", payload={"hash": digest})[0] == 200
            if args.automatic:
                automatic = {"mode": "auto", "verify_only": False}
                new_info = {**info, b"name": b"automatic-new"}
                new_manifest = bencode({b"info": new_info, b"announce": b"http://127.0.0.1:1/announce"})
                new_hash = hashlib.sha1(bencode(new_info)).hexdigest().upper()
                status, added = api(API + "?action=add-file", cookie=cookie, payload=new_manifest, options=automatic)
                assert status == 200 and added["accepted"] and added["hash"] == new_hash, (status, added)
                assert api(API + "?action=stop", cookie=cookie, payload={"hash": new_hash})[0] == 200
                status, same = api(API + "?action=add-file", cookie=cookie, payload=new_manifest, options=automatic)
                assert status == 200 and same["existing"] and same["hash"] == new_hash, (status, same)
                row = api(cookie=cookie)[1]["torrents"][0]
                assert row["completion_policy"] == "standard" and not row["started"], row
                # An existing session can own files larger than an ARM 32-bit off_t.
                large_file = "/srv/revival/data/torrents/automatic-new"
                shell(guest, f"dd if=/dev/zero of={large_file} bs=1M seek=3072 count=1")
                status, review = api(API + "?action=add-file", cookie=cookie,
                                     payload=compact_torrent, options=automatic)
                assert status == 200 and review["review"] and not review["accepted"] and review["plan"] == "reuse", review
                assert api(API + "?action=remove", cookie=cookie, payload={"hash": new_hash})[0] == 200
                shell(guest, f"test -f {large_file} && unlink {large_file}")
                expect_empty(cookie=cookie)
            if args.padding_sizes:
                pad_size = 16384
                contents = b"a" + bytes(pad_size) + b"b"
                padded_info = {
                    b"name": b"padded-fixture", b"piece length": pad_size,
                    b"files": [{b"path": [b"first"], b"length": 1},
                               {b"path": [b".pad", b"16384"], b"length": pad_size, b"attr": b"p"},
                               {b"path": [b"last"], b"length": 1}],
                    b"pieces": hashlib.sha1(contents[:pad_size]).digest() +
                               hashlib.sha1(contents[pad_size:]).digest(),
                }
                padded = bencode({b"info": padded_info, b"announce": b"http://127.0.0.1:1/announce"})
                padded_hash = hashlib.sha1(bencode(padded_info)).hexdigest().upper()
                verify = {"mode": "auto", "verify_only": True}
                sizes = {"size_bytes": len(contents), "payload_bytes": 2, "padding_bytes": pad_size}
                status, preview = api(inspect, cookie=cookie, payload=padded, options=verify)
                assert status == 200 and preview["file_count"] == 2, (status, preview)
                assert all(preview[key] == value for key, value in sizes.items()), preview
                assert api(API + "?action=add-file", cookie=cookie, payload=padded, options=verify)[0] == 200
                status, report = api(cookie=cookie)
                assert status == 200 and report["summary"]["padding_sizes_supported"], report
                row = report["torrents"][0]
                assert row["hash"] == padded_hash and all(row[key] == value for key, value in sizes.items()), row
                status, files = api(API + "?action=files", cookie=cookie, payload={"hash": padded_hash})
                assert status == 200 and [row["padding"] for row in files["files"]] == [False, True, False], files
                assert api(API + "?action=remove", cookie=cookie, payload={"hash": padded_hash})[0] == 200
                expect_empty(cookie=cookie)
                print("PASS HTTPS payload and logical sizes, manifest preview and padding file flags")
            test_path = "/srv/revival/data/torrents/Verifica Caffè"
            shell(guest, f"mkdir '{test_path}' && chown 1000:1000 '{test_path}'")
            options["directory"] = "Verifica Caffè"
            if args.incremental:
                options["completion"] = "incremental"
            if args.automatic:
                options = {**options, "mode": "auto", "completion": "full"}
            status, preview = api(inspect, client="client", payload=compact_torrent, options=options)
            assert status == 200 and preview["existing_files"] == 0, (status, preview)
            status, verification = api(API + "?action=add-file", cookie=cookie,
                                       payload=compact_torrent, options=options)
            assert status == 200 and verification["hash"] == digest, (status, verification)
            status, snapshot = api(cookie=cookie)
            assert status == 200 and snapshot["torrents"][0]["verify_only"] is True, (status, snapshot)
            if args.incremental:
                row = snapshot["torrents"][0]
                assert row["completion_policy"] == "incremental", row
                assert row["completion_mode"] == "" and row["completion_bytes"] == 0, row
            if args.automatic:
                assert snapshot["torrents"][0]["completion_policy"] == "full", snapshot
            refused = api(API + "?action=resume", client="client", payload={"hash": digest})
            assert refused[0] == 409 and refused[1]["error"] == "torrent_verification_pending", refused
            assert api(API + "?action=remove", client="client", payload={"hash": digest})[0] == 200
            shell(guest, f"test ! -e '{test_path}/synthetic'")
            shell(guest, "chmod 0555 /srv/revival/data/torrents")
            blocked = api(API + "?action=add-file", cookie=cookie, payload=compact_torrent)
            assert blocked[0] == 409 and blocked[1]["error"] == "torrent_destination", blocked
            shell(guest, "chmod 0755 /srv/revival/data/torrents")
            magnet_hash = "0123456789ABCDEF0123456789ABCDEF01234567"
            magnet = "magnet:?xt=urn:btih:" + base64.b32encode(bytes.fromhex(magnet_hash)).decode().lower()
            status, added = api(API + "?action=add", cookie=cookie,
                                payload={"magnet": magnet + "&tr=http%3A%2F%2F127.0.0.1%3A1%2Fannounce",
                                         "completion": "standard"})
            assert status == 200 and added["accepted"] and added["hash"] == magnet_hash, (status, added)
            row = api(cookie=cookie)[1]["torrents"][0]
            assert row["hash"] == magnet_hash and row["completion_policy"] == "standard" and not row["metadata_only"]
            dropped = api(API + "?action=add", cookie=cookie, payload={"magnet": "magnet:?xt=urn:btih:" + "f" * 40})
            assert dropped[0] == 409 and dropped[1]["error"] == "torrent_no_tracker", dropped
            assert api(API + "?action=remove", cookie=cookie, payload={"hash": magnet_hash})[0] == 200
            prepare = API + "?action=prepare-magnet"
            link = {"magnet": magnet + "&tr=http%3A%2F%2F127.0.0.1%3A1%2Fannounce"}
            if args.automatic:
                link["mode"] = "auto"
            assert api(prepare, payload=link)[0] in (401, 403)
            assert api(prepare, client="client", payload=link, foreign=True)[0] == 403
            status, probe = api(prepare, client="client", payload=link)
            assert status == 200 and probe["hash"] == magnet_hash and probe["metadata_pending"], (status, probe)
            request = {"hash": magnet_hash, "mode": "auto" if args.automatic else "reuse", "verify_only": True,
                       "completion": "incremental" if args.incremental else "full"}
            inspect_magnet = API + "?action=inspect-magnet"
            status, pending = api(inspect_magnet, cookie=cookie, payload=request)
            assert status == 200 and pending["metadata_pending"], (status, pending)
            row = api(cookie=cookie)[1]["torrents"][0]
            assert row["metadata_only"] and row["metadata_pending"], row
            assert api(API + "?action=apply-magnet", cookie=cookie, payload=request)[0] == 409
            assert api(API + "?action=resume", client="client", payload={"hash": magnet_hash})[0] == 409
            assert api(API + "?action=remove", cookie=cookie, payload={"hash": magnet_hash})[0] == 200
            expect_empty(cookie=cookie)
            shell(guest, f"grep -Fx 'fixture torrent data' /srv/revival/data/torrents/synthetic && "
                  f"{SERVICE} stop && umount /srv/revival/data && mdadm --stop /dev/md0")
            FIXTURE["stop"](guest)
            print("PASS ARM HTTPS mTLS and native rTorrent, binary preview/options, 8-MiB upload, destination, v1 magnet and kept data")
        finally:
            guest.close(force=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("qemu", "kernel", "dtb", "dtc", "disk", "log"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--incremental", action="store_true", help="Require the experimental completion policy")
    parser.add_argument("--automatic", action="store_true", help="Qualify automatic imports and stable completion policies")
    parser.add_argument("--padding-sizes", action="store_true", help="Verify payload and padded sizes through the API")
    args = parser.parse_args()
    before = FIXTURE["digest"](args.disk)
    with TemporaryDirectory(prefix="revival-torrent-https-") as work:
        run(args, Path(work))
    assert FIXTURE["digest"](args.disk) == before
