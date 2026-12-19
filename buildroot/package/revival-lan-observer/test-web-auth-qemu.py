#!/usr/bin/env python3
"""Exercise native web authentication and certificate-only access in an ARM snapshot."""

import argparse
from datetime import datetime, timezone
from hashlib import file_digest
import http.cookies
import json
import os
from pathlib import Path
import re
import runpy
import secrets
import subprocess
from tempfile import TemporaryDirectory
from urllib.parse import urlencode

import pexpect

HERE = Path(__file__).resolve().parent
BASIC = runpy.run_path(str(HERE / "test-image-qemu.py"))
shell, put_text, free_port = (BASIC[name] for name in ("shell", "put_text", "free_port"))
LAN = "10.0.2.15"
SECOND_LAN = "10.0.2.18"
LINK_LOCAL = "169.254.42.16"
STATE = "/var/lib/revival-state/observer"
START = f"/usr/sbin/revival-observer {LAN} --state"
MANAGED = "/run/revival-observer-service"


def test(args, work):
    BASIC["issue_certificates"](work, administrator_test=True)
    port, mtls = free_port(), free_port()
    secondary = f"{SECOND_LAN}:8443" if args.autonomous and not args.listener_trial else ":9443"
    net = (f"user,id=lab,restrict=on,hostfwd=tcp:127.0.0.1:{port}-:8443,"
           f"hostfwd=tcp:127.0.0.1:{mtls}-{secondary}")
    tree = subprocess.check_output([args.dtc, "-q", "-I", "dtb", "-O", "dts", args.dtb], text=True)
    assert tree.count("\tchosen {") == 1 and "rng-seed" not in tree
    tree = tree.replace("\tchosen {", f"\tchosen {{\n\t\trng-seed = [{os.urandom(64).hex(' ')}];")
    dtb = work / "seeded.dtb"
    subprocess.run([args.dtc, "-q", "-I", "dts", "-O", "dtb", "-o", dtb, "-"],
                   input=tree, text=True, check=True)
    options = ["-M", "versatilepb", "-cpu", "arm926", "-m", "256", "-nographic", "-no-reboot",
               "-audio", "none", "-monitor", "none", "-snapshot", "-kernel", str(args.kernel),
               "-dtb", str(dtb), "-drive", f"file={args.disk},if=scsi,format=raw",
               "-append", "console=ttyAMA0,115200 root=/dev/sda1 rootwait ro rootflags=noload init=/bin/sh panic=-1",
               "-netdev", net, "-device", "rtl8139,netdev=lab,romfile="]
    if args.native_ipv4:
        options.remove("-no-reboot")
    if args.files_samba:
        for label in ("files-member-a", "files-member-b"):
            member = work / label
            with member.open("xb") as target:
                target.truncate(32 * 1024**2)
            options += ["-drive", f"file={member},if=scsi,format=raw"]
    cert = work / "native-server.crt"
    headers = work / "response-headers"

    def api(path, *, payload=None, cookie=None, foreign=False, certificate=False, alt=False, hostname=None,
            padding=0, raw=False):
        renumber = args.autonomous and not args.listener_trial
        tls_port = 9443 if alt and not renumber else 8443
        hostname = hostname or (SECOND_LAN if alt and renumber else LAN)
        endpoint = f"https://{hostname}:{tls_port}"
        curl = ["curl", "--noproxy", "*", "-sS", "--max-time", "10", "--cacert", str(cert),
                "--connect-to", f"{hostname}:{tls_port}:127.0.0.1:{mtls if alt else port}",
                "-D", str(headers), "-w", "\n%{http_code}"]
        if certificate:
            curl += ["--cert", str(work / "client.crt"), "--key", str(work / "client.key")]
        binary = isinstance(payload, bytes)
        if payload is not None:
            curl += ["-H", "Content-Type: " + ("application/octet-stream" if binary else "application/json"),
                     "-H", "X-Revival-Admin: 1",
                     "-H", "Origin: " + ("https://different.invalid" if foreign else endpoint), "--data-binary", "@-"]
        if cookie:
            curl += ["--cookie", cookie]
        content = payload
        if payload is not None and not binary:
            content = b" " * padding + json.dumps(payload).encode()
        result = subprocess.run([*curl, endpoint + path], input=content, capture_output=True, timeout=12)
        if result.returncode:
            return 0, {}
        body, _, code = result.stdout.rpartition(b"\n")
        if raw:
            return int(code), body
        return int(code), json.loads(body) if body.startswith((b"{", b"[")) else {}

    def verify_dashboard_assets(**connection):
        if args.dashboard_public is None:
            return
        content_types = {".html": "text/html", ".js": "text/javascript", ".css": "text/css"}
        assets = sorted(args.dashboard_public.iterdir())
        assert {"index.html", "dashboard-assets.js", "view-sftp.html", "view-sftp.js"} <= {p.name for p in assets}
        for asset in assets:
            assert asset.is_file() and re.fullmatch(r"[a-z][a-z0-9-]*\.(html|js|css)", asset.name), asset.name
            endpoint = "/" if asset.name == "index.html" else f"/{asset.name}"
            code, received = api(endpoint, raw=True, **connection)
            assert code == 200 and received == asset.read_bytes(), (endpoint, code)
            expected = "content-type: " + content_types[asset.suffix]
            assert expected in headers.read_text().lower(), (endpoint, expected)
        print(f"PASS byte-identical dashboard assets over {'mTLS' if connection else 'native HTTPS'} ({len(assets)})")

    def login(password, *, username="admin", default=False, alt=False, administrator=True):
        status, body = api("/api/session?action=login", payload={"username": username, "password": password}, alt=alt)
        assert status == 200 and body == {"authenticated": True, "username": username,
                                         "default_password": default,
                                         "administrator": administrator}, (status, body)
        cookie = http.cookies.SimpleCookie()
        match = re.search(r"^Set-Cookie: (.*)$", headers.read_text(), re.M | re.I)
        assert match
        cookie.load(match.group(1))
        token = cookie["__Host-revival-session"]
        assert token["secure"] and token["httponly"] and token["samesite"] == "Strict" and token["path"] == "/"
        return f"{token.key}={token.value}"

    options.insert(0, str(args.qemu))
    with args.log.open("w") as log:
        guest = pexpect.spawn(options[0], options[1:], timeout=40, encoding="utf-8", codec_errors="replace")
        guest.logfile_read = log

        def private_text(path, contents):
            previous = guest.logfile_read
            guest.logfile_read = None
            try:
                put_text(guest, path, contents)
            finally:
                guest.logfile_read = previous

        def history_actions():
            initial = login("admin", default=True)
            password = secrets.token_urlsafe(18)
            assert api("/api/session?action=password", cookie=initial,
                       payload={"current_password": "admin", "new_password": password}) == (200, {"authenticated": False})
            owner, peer = login(password), login(password)
            status, accounts = api("/api/accounts", cookie=owner)
            assert status == 200
            status, created = api("/api/accounts?action=account-create", cookie=owner,
                                  payload={"name": "history-fixture", "revision": accounts["revision"]})
            assert status == 200
            user_password = secrets.token_urlsafe(18)
            status, _ = api("/api/accounts?action=account-password", cookie=owner,
                            payload={"name": "history-fixture", "password": user_password,
                                     "revision": created["revision"]})
            assert status == 200
            user = login(user_password, username="history-fixture", administrator=False)

            episode = "a" * 32
            shell(guest, "mkdir -p -m 0700 /run/revival-log && mkdir -p -m 0755 /run/revival-storage-events && "
                  "(umask 077; printf 'history-test-old\\n' >/run/revival-log/messages) && "
                  "/usr/sbin/revival-log-snapshot --persist && "
                  "/usr/libexec/revival/storage-event warning history-test-old 'Old storage event' && "
                  "read -r uptime _ </proc/uptime && "
                  f"printf 'v2 %s error smart-failure 2 {episode}\\n' \"${{uptime%%.*}}\" "
                  ">/run/revival-storage-events/active-alert && chmod 0644 /run/revival-storage-events/active-alert")

            status, logs = api("/api/logs", cookie=owner)
            assert status == 200 and "history-test-old\n" in logs["text"] and logs["cursor"]
            status, telemetry = api("/api/telemetry", cookie=owner)
            assert status == 200 and telemetry["storage_events"]["events"][-1]["code"] == "history-test-old"
            assert telemetry["storage_alert"]["id"] == episode
            assert api("/api/storage-alert", cookie=owner, payload={"id": episode}) == (
                200, {"schema": 1, "acknowledged": True})

            logs_route = "/api/logs?action=clear-view"
            storage_route = "/api/storage-events?action=clear-history"
            cursor = {"cursor": logs["cursor"]}
            revision = {"revision": telemetry["storage_events"]["revision"]}
            assert api("/api/logs", cookie=user)[0] in (401, 403)
            for route, payload in ((logs_route, cursor), (storage_route, revision)):
                assert api(route, payload=payload)[0] in (401, 403), route
                assert api(route, cookie=user, payload=payload)[0] in (401, 403), route
                assert api(route, cookie=owner, payload=payload, foreign=True)[0] == 403, route
                assert api(route, cookie=owner)[0] == 400, route

            shell(guest, "printf 'history-test-new\\n' >>/run/revival-log/messages && "
                  "/usr/libexec/revival/storage-event warning history-test-new 'New storage event'")
            assert api(logs_route, cookie=owner, payload=cursor) == (200, {"schema": 1, "cleared": True})
            status, logs = api("/api/logs", cookie=peer)
            assert status == 200 and "history-test-new\n" in logs["text"] and "history-test-old" not in logs["text"]
            assert api(storage_route, cookie=owner, payload=revision)[0] == 409
            status, sample = api("/api/telemetry", cookie=peer)
            assert status == 200 and sample["storage_events"]["events"][-1]["code"] == "history-test-new"
            assert api(storage_route, cookie=owner, payload={"revision": sample["storage_events"]["revision"]}) == (
                200, {"schema": 1, "cleared": True})
            status, sample = api("/api/telemetry", cookie=peer)
            assert status == 200 and not sample["storage_events"]["events"]
            assert sample["storage_alert"] == {"id": episode, "severity": "error", "code": "smart-failure",
                                               "bay": 2, "acknowledged": True}
            shell(guest, "grep -qx history-test-old /run/revival-log/messages && "
                  "grep -qx history-test-old /var/lib/revival-state/log/latest && "
                  "grep -q history-test-new /run/revival-storage-events/lcd-alert && "
                  "test -f /var/lib/revival-state/storage-events/history.tsv && "
                  "test ! -s /var/lib/revival-state/storage-events/history.tsv")
            print("PASS native cookie history clearing, cross-session effects, authorization and diagnostics")

        def linked_web_password(password):
            samba = "/var/lib/revival-state/samba"
            config = "/run/samba-linked-test.conf"
            shell(guest, f"umask 077; mkdir -p /run/revival-smb/state {samba}/private {samba}/state && "
                  "mkdir -m 0755 /run/samba-test-data && "
                  f"sed -e 's|^    private dir = .*|    private dir = {samba}/private|' "
                  f"-e 's|^    state directory = .*|    state directory = {samba}/state|' "
                  f"-e 's|^    path = .*|    path = /run/samba-test-data|' /etc/revival/smb-read-only.conf >{config}")
            owner = secrets.token_urlsafe(18)
            private_text("/run/samba-owner-password", owner + "\n" + owner + "\n")
            shell(guest, f"smbpasswd -c {config} -s -a revival </run/samba-owner-password && rm /run/samba-owner-password")
            status, data = api("/api/access", alt=True, certificate=True)
            assert status == 200 and {"name": "admin", "uid": 3000} in data["linux_candidates"]
            payload = {"name": "admin", "identity": "linux", "permission": "read",
                       "password": password, "revision": data["revision"]}
            status, data = api("/api/access?action=create", payload=payload, alt=True, certificate=True)
            assert status == 200 and data["users"][0]["linked"] and not data["users"][0]["syncing"]
            old_session = login(password)
            updated = secrets.token_urlsafe(18)
            change = {"current_password": password, "new_password": updated}
            assert api("/api/session?action=password", payload=change, cookie=old_session) == (200, {"authenticated": False})
            assert api("/api/session?action=login", payload={"username": "admin", "password": password})[0] == 401
            assert api("/api/admin", cookie=login(updated)) == (200, {"result": "ok"})
            private_text("/run/samba-old.auth", f"username = admin\npassword = {password}\n")
            private_text("/run/samba-new.auth", f"username = admin\npassword = {updated}\n")
            shell(guest, f"revival-access --render {config} && /usr/sbin/smbd -D -s {config} "
                  f"--option=interfaces={LAN} && sleep 1 && "
                  f"! smbclient //{LAN}/data -A /run/samba-old.auth -m SMB3 --client-protection=encrypt -c ls && "
                  f"smbclient //{LAN}/data -A /run/samba-new.auth -m SMB3 --client-protection=encrypt -c ls && "
                  "kill -TERM $(pidof smbd) && rm /run/samba-old.auth /run/samba-new.auth")
            print("PASS linked Linux-Samba credential changes through the authenticated personal HTTPS route")

        def file_mutations(owner, user, user_password):
            data = "/srv/revival/data"
            samba = "/var/lib/revival-state/samba"
            smb_config = "/run/files-samba.conf"
            thermal = "/run/files-thermal-fixture"

            def files_page(share, path="", *, cookie=owner):
                query = urlencode({"share": share, "path": path})
                return api("/api/files?" + query, cookie=cookie)

            def change_file(action, share, path, name, *, cookie=owner, **fields):
                return api("/api/files?action=" + action, cookie=cookie,
                           payload={"share": share, "path": path, "name": name, **fields})

            def legacy_permission(permission):
                status, users = api("/api/access", cookie=owner)
                assert status == 200 and users["users"], (status, users)
                result = api("/api/access?action=permission", cookie=owner,
                             payload={"revision": users["revision"], "name": "fixture-user",
                                      "permission": permission})
                assert result[0] == 200, result

            def ordinary_volume(share):
                roots = api("/api/files", cookie=user)
                assert roots[0] == 200 and any(row["name"] == share for row in roots[1]), roots
                status, page = files_page(share, cookie=user)
                assert status == 200 and page["volume"] and not page["writable"], (status, page)
                assert {"Download", "Multimedia", "Download-other"} <= {row["name"] for row in page["entries"]}, page
                assert files_page(share, "Private", cookie=user)[0] == 403
                assert files_page(share, "amule", cookie=user)[0] == 403
                status, archive = files_page(share, "Download-other", cookie=user)
                assert status == 200 and not archive["writable"], (status, archive)
                assert change_file("mkdir", share, "Download-other", "not-writable", cookie=user)[0] == 403
                legacy_permission("write")
                status, page = files_page(share, cookie=user)
                assert status == 200 and page["writable"], (status, page)
                assert change_file("mkdir", share, "", "User folder", cookie=user)[0] == 200
                assert change_file("rename", share, "", "User folder", cookie=user, new_name="User archive")[0] == 200
                assert change_file("move", share, "Download", "user-sample",
                                   cookie=user, destination="Private")[0] == 403
                assert change_file("move", share, "Download", "user-sample",
                                   cookie=user, destination="Download-other")[0] == 200
                assert change_file("move", share, "Download-other", "user-sample", cookie=user, destination="")[0] == 200
                shell(guest, f"test -d '{data}/User archive' && "
                      f"grep -qx user-sample {data}/user-sample && "
                      f"test ! -e {data}/Download/user-sample && test ! -e {data}/Private/user-sample && "
                      f"test ! -e {data}/Download-other/not-writable && test ! -e {data}/Download-other/user-sample")
                legacy_permission("read")
                print("PASS HTTPS ordinary user follows Samba read/write entitlement across the volume and POSIX restrictions")

            def volume_mutations(share):
                status, page = files_page(share)
                assert status == 200 and page["volume"] and page["writable"], (status, page)
                assert change_file("mkdir", share, "Private", "denied")[0] == 403
                assert change_file("mkdir", share, "Download-other", "Maintenance")[0] == 200
                assert change_file("mkdir", share, "Download", "Nuova cartella")[0] == 200
                duplicate = change_file("mkdir", share, "Download", "Nuova cartella")
                assert duplicate == (409, {"error": "name_conflict"}), duplicate
                assert change_file("mkdir", share, "Download/Nuova cartella", "inside")[0] == 200
                assert change_file("mkdir", share, "Multimedia", "Album")[0] == 200
                rejected = change_file("move", share, "Download", "volume-sample", destination="Private")
                assert rejected[0] == 403, rejected
                assert change_file("move", share, "Private", "private-sample", destination="Download")[0] == 403
                assert change_file("move", share, "Download", "volume-sample", destination="Download/../Private")[0] == 400
                shell(guest, f"grep -qx volume-sample {data}/Download/volume-sample && "
                      f"grep -qx private-sample {data}/Private/private-sample && "
                      f"test ! -e {data}/Private/volume-sample && test ! -e {data}/Download/private-sample")
                assert change_file("move", share, "Download", "volume-sample", destination="Multimedia/Album")[0] == 200
                shell(guest, f"grep -qx volume-sample {data}/Multimedia/Album/volume-sample && "
                      f"test ! -e {data}/Download/volume-sample && test ! -e {data}/denied && "
                      f"test ! -e {data}/Private/denied && test ! -e {data}/Download-other/denied")
                status, album = files_page(share, "Multimedia/Album")
                assert status == 200 and album["writable"], (status, album)
                assert {row["name"] for row in album["entries"]} == {"volume-sample"}, album
                print("PASS HTTPS administrator maintenance, Linux directory permissions, collision and Download/Multimedia move")

            def amule_completed(share):
                available = shell(guest, "if test -x /usr/libexec/revival/config/adapters/amule && "
                                  "grep -q '^revival-amule:x:454:454:' /etc/passwd; then echo aMule-runtime-present; fi")
                if "aMule-runtime-present" not in available.splitlines():
                    print("SKIP HTTPS aMule completed files, runtime absent from the test image")
                    return
                settings = "/var/lib/revival-state/apps/data/amule"
                shell(guest, f"(umask 077; mkdir -p {settings}; "
                      r'''awk -F '\t' 'BEGIN {OFS="\t"} $1=="incoming_dir" {$2="complete-fixture"} '''
                      r'''$1=="temp_dir" {$2="temp-private"} {print}' /etc/revival/amule-defaults.tsv '''
                      f">{settings}/settings) && "
                      f"mkdir -m 0711 {data}/amule && "
                      f"mkdir -m 0700 {data}/amule/complete-fixture {data}/amule/temp-private && "
                      f"printf 'completed\\n' >{data}/amule/complete-fixture/ready.dat && "
                      f"printf 'private\\n' >{data}/amule/temp-private/partial.dat && "
                      f"chown -R 454:454 {data}/amule/complete-fixture {data}/amule/temp-private && "
                      f"chmod 0750 {data}/amule/complete-fixture")
                status, completed = files_page(share, "amule")
                assert status == 200 and completed["amule_completed"], (status, completed)
                assert completed["path"] == "amule" and not completed["writable"], completed
                assert {row["name"] for row in completed["entries"]} == {"ready.dat"}, completed
                assert files_page(share, "amule/temp-private")[0] == 404
                assert change_file("mkdir", share, "amule", "denied")[0] == 403
                assert change_file("delete", share, "amule", "ready.dat")[0] == 403
                assert change_file("rename", share, "", "amule", new_name="renamed-service-folder")[0] == 403
                assert change_file("rename", share, "", "User archive", new_name="amule")[0] == 403
                assert change_file("move", share, "Download-other", "Maintenance", destination="amule")[0] == 403
                status, root = files_page(share)
                assert status == 200 and not next(row for row in root["entries"] if row["name"] == "amule")["can_move"]
                assert files_page(share, "amule", cookie=user)[0] == 403
                status, root = files_page(share, cookie=user)
                assert status == 200 and all(row["name"] != "amule" for row in root["entries"])
                shell(guest, f"grep -qx completed {data}/amule/complete-fixture/ready.dat && "
                      f"grep -qx private {data}/amule/temp-private/partial.dat && "
                      f"test ! -e {data}/amule/complete-fixture/denied")
                print("PASS HTTPS aMule lists configured completed data in read-only scope, excluding temporary files")

            # Use two disposable QEMU disks and the real data-mount validator.
            shell(guest, "mdadm --create /dev/md0 --metadata=1.0 --level=1 --raid-devices=2 "
                  "--bitmap=none --assume-clean --run /dev/sdb /dev/sdc && "
                  f"mkfs.ext4 -q /dev/md0 && mount -t ext4 -o errors=remount-ro /dev/md0 {data}")
            shell(guest,
                  f"mkdir -p {data}/Legacy {data}/Team/Album {data}/Private {data}/Download "
                  f"{data}/Multimedia {data}/Download-other && "
                  f"printf 'revival-files\\n' >{data}/Team/sample && "
                  f"printf 'volume-sample\\n' >{data}/Download/volume-sample && "
                  f"printf 'user-sample\\n' >{data}/Download/user-sample && "
                  f"printf 'private-sample\\n' >{data}/Private/private-sample && "
                  f"chown -R revival:revival {data}/Legacy {data}/Team {data}/Download "
                  f"{data}/Multimedia {data}/Download-other && "
                  f"chmod 0777 {data} && chmod 0700 {data}/Private && chmod 0750 {data}/Team {data}/Team/Album")
            shell(guest,
                  "md_uuid=$(mdadm --detail --export /dev/md0 | sed -n 's/^MD_UUID=//p') && "
                  r'''fs_uuid=$(blkid /dev/md0 | sed -n 's/.* UUID="\([^"]*\)".*/\1/p') && '''
                  f"mount_id=$(awk '$5==\"{data}\" {{print $1}}' /proc/self/mountinfo) && "
                  "(umask 077; printf '%s %s %s %s %s\\n' "
                  "\"$(cat /sys/class/block/md0/diskseq)\" \"$(cat /sys/class/block/md0/dev)\" "
                  "\"$md_uuid\" \"$fs_uuid\" \"$mount_id\" >/run/revival-raid-write.owner && "
                  "touch /run/revival-raid-startup.lock)")
            put_text(guest, thermal, "#!/bin/sh\ntest \"$#:$1\" = 1:ready")
            shell(guest, f"chmod 0755 {thermal} && mount --bind {thermal} /usr/sbin/revival-thermal && "
                  "revival-raid-read-write cached-status && "
                  f"(umask 077; mkdir -p /run/revival-smb/state {samba}/private {samba}/state && "
                  f"sed -e 's|^    private dir = .*|    private dir = {samba}/private|' "
                  f"-e 's|^    state directory = .*|    state directory = {samba}/state|' "
                  f"/etc/revival/smb-read-only.conf >{smb_config})")
            owner_password = secrets.token_urlsafe(18)
            private_text("/run/files-owner-password", f"{owner_password}\n{owner_password}")
            shell(guest, f"smbpasswd -c {smb_config} -s -a revival </run/files-owner-password && "
                  "unlink /run/files-owner-password")
            status, users = api("/api/access", cookie=owner)
            assert status == 200
            linked = {"name": "fixture-user", "identity": "linux", "permission": "read",
                      "password": user_password, "revision": users["revision"]}
            assert api("/api/access?action=create", payload=linked, cookie=owner)[0] == 200
            status, current = api("/api/config?domain=samba", cookie=owner)
            assert status == 200
            primary = current["values"]["share_name"]
            assert current["values"]["share_directory"] == ".", current
            ordinary_volume(primary)
            volume_mutations(primary)
            amule_completed(primary)
            status, draft = api("/api/config?domain=samba&action=save", cookie=owner,
                                payload={"revision": current["revision"],
                                         "values": {**current["values"], "share_directory": "Legacy"}})
            assert status == 200, draft
            assert api("/api/config?domain=samba&action=apply", cookie=owner,
                       payload={"revision": draft["revision"]})[0] == 200
            roots = api("/api/files", cookie=owner)
            assert roots[0] == 200 and any(row["name"] == "@volume" for row in roots[1]), roots
            status, volume = files_page("@volume", "Multimedia")
            assert status == 200 and volume["volume"] and volume["writable"], (status, volume)
            assert files_page("@volume", cookie=user)[0] == 403
            assert change_file("mkdir", primary, "", "denied", cookie=user)[0] == 403
            status, accounts = api("/api/accounts", cookie=owner)
            assert status == 200
            status, accounts = api("/api/accounts?action=group-create", cookie=owner,
                                   payload={"revision": accounts["revision"], "name": "file-test"})
            assert status == 200
            status, accounts = api("/api/accounts?action=group-members", cookie=owner,
                                   payload={"revision": accounts["revision"], "name": "file-test",
                                            "members": ["fixture-user"]})
            assert status == 200
            status, policy = api("/api/share-permissions", cookie=owner)
            assert status == 200 and policy["legacy"]["directory"] == "Legacy" and "directories" not in policy
            assert policy["legacy"]["encryption"] == "required"
            group = next(group for group in policy["groups"] if group["name"] == "file-test")
            share = {"name": "Project", "directory": "Team", "encryption": "if_required",
                     "groups": [{**group, "permission": "write"}]}
            result = api("/api/share-permissions?action=save", cookie=owner,
                         payload={"revision": policy["revision"], "shares": [share]})
            assert result[0] == 200 and result[1]["shares"] == [share], result
            assert api("/api/share-permissions", alt=True, certificate=True) == result
            assert api("/api/share-permissions?action=save", cookie=owner, padding=4000,
                       payload={"revision": result[1]["revision"], "shares": [share]}) == result
            assert {"name": "Project", "permission": "write"} in api("/api/files", cookie=user)[1]
            # Keep a real check in progress across the HTTPS requests on the
            # two disposable members. Only the live mount guard should pass.
            md = "/sys/class/block/md0/md"
            shell(guest, f"cd {md} && echo 2048 >sync_max && echo check >sync_action && "
                  "grep -Fx check sync_action && grep -Fx 0 mismatch_cnt && cd / && "
                  "revival-raid-read-write live-status && ! revival-raid-read-write cached-status && "
                  f"inode=$(stat -c %i {data}/Team/sample)")
            status, readonly = files_page(primary, cookie=user)
            assert status == 200 and not readonly["writable"], (status, readonly)
            assert change_file("mkdir", primary, "", "denied", cookie=user)[0] == 403
            shell(guest, "exec 8</run/revival-raid-startup.lock && flock -n 8")
            busy = (503, {"error": "storage_busy"})
            assert files_page("Project", cookie=user) == busy
            assert change_file("mkdir", "Project", "", "denied", cookie=user) == busy
            shell(guest, "exec 8>&-")
            state, listed = api("/api/files?share=Project&path=&offset=0", cookie=user)
            assert state == 200 and listed["writable"] and {row["name"] for row in listed["entries"]} == {"Album", "sample"}, listed
            assert api("/api/files?share=Private", cookie=user)[0] == 403
            assert api("/api/files?share=Project&path=..%2FPrivate", cookie=user)[0] == 400
            assert change_file("mkdir", "Project", "Album", "Scoped folder", cookie=user)[0] == 200
            assert change_file("mkdir", "Project", "Album", "Scoped folder", cookie=user)[0] == 409
            item = {"share": "Project", "path": "", "name": "sample"}
            assert api("/api/files?action=rename", cookie=user, payload={**item, "new_name": "Album"})[0] == 409
            assert api("/api/files?action=rename", cookie=user, payload={**item, "new_name": "renamed"})[0] == 200
            assert api("/api/files?action=move", cookie=user,
                       payload={**item, "name": "renamed", "destination": "Album"})[0] == 200
            shell(guest, f"grep -qx revival-files {data}/Team/Album/renamed && "
                  f'test "$inode" = "$(stat -c %i {data}/Team/Album/renamed)"')
            assert api("/api/files?action=delete", cookie=user,
                       payload={**item, "path": "Album", "name": "renamed"})[0] == 200
            shell(guest, f"cd {md} && grep -Fx check sync_action && grep -Fx 0 mismatch_cnt && "
                  "echo idle >sync_action && echo repair >sync_action && grep -Fx repair sync_action && cd /")
            unavailable = (503, {"error": "volume_unavailable"})
            assert files_page("Project", cookie=user) == unavailable
            assert change_file("mkdir", "Project", "", "denied", cookie=user) == unavailable
            shell(guest, f"test ! -e {data}/Team/denied && cd {md} && grep -Fx repair sync_action && "
                  "echo idle >sync_action && echo max >sync_max && cd / && revival-raid-read-write cached-status")
            print("PASS HTTPS scoped listing and mutations during healthy RAID1 check, denied during repair")
            nested = {**share, "name": "ProjectAlbum", "directory": "Team/Album", "encryption": "required"}
            grants = [{**group, "permission": "write"}]
            status, configured = api("/api/share-permissions?action=save", cookie=owner,
                                     payload={"revision": result[1]["revision"], "shares": [share, nested],
                                              "primary_groups": grants, "primary_encryption": "if_required"})
            assert status == 200 and configured["primary_groups"] == grants and "directories" not in configured
            assert configured["legacy"]["encryption"] == "if_required" and configured["shares"][0] == share
            assert "encryption" not in configured["shares"][1]
            assert files_page(primary, cookie=user)[1]["writable"]
            assert [row["name"] for row in files_page("ProjectAlbum", cookie=user)[1]["entries"]] == ["Scoped folder"]
            status, current = api("/api/accounts", cookie=owner)
            assert status == 200
            assert api("/api/accounts?action=group-members", cookie=owner,
                       payload={"revision": current["revision"], "name": "file-test", "members": []})[0] == 200
            assert api("/api/files?share=Project", cookie=user)[0] == 403
            assert files_page(primary, cookie=user)[0] == 403
            shell(guest, f"test ! -e {data}/Team/Album/renamed && test -d '{data}/Team/Album/Scoped folder' && "
                  f"test -d {data}/Private && "
                  f"umount /usr/sbin/revival-thermal && umount {data} && mdadm --stop /dev/md0")
            print("PASS HTTPS grouped files, confined mkdir/rename/move/delete, real data validator and access revocation")

        def launch(guest_port=8443):
            shell(guest, f"{START} >/run/observer.log 2>&1 & echo $! >/run/observer.pid")
            listening = (f"awk -v endpoint=0F02000A:{guest_port:04X} -v uid=$(id -u revival-web) "
                         "'$2==endpoint && $4==\"0A\" && $8==uid {found=1} END {exit !found}' /proc/net/tcp")
            try:
                shell(guest, f"for cycle in 1 2 3 4 5 6 7; do {listening} && break; sleep 1; done; {listening}")
            except RuntimeError:
                print(shell(guest, "cat /run/observer.log"))
                raise

        def await_endpoint(address, port=8443):
            applies = f"grep -q '^eth0 {address} [0-9./]* {port} ' {MANAGED}/endpoint 2>/dev/null"
            try:
                shell(guest, f"for cycle in $(seq 20); do {applies} && break; sleep 1; done; {applies}")
            except RuntimeError:
                shell(guest, f"cat {MANAGED}/status; cat /run/interface; ls -ld {MANAGED}/*; ps | grep lighttpd")
                raise
            status = shell(guest, f"cat {MANAGED}/endpoint")
            return next(line.split() for line in status.splitlines() if line.startswith("eth0 "))

        def await_certificate(digest):
            present = f"grep -Fxq '{digest}' {MANAGED}/tls-active 2>/dev/null"
            try:
                shell(guest, f"for cycle in $(seq 22); do {present} && break; sleep 1; done; {present}")
            except RuntimeError:
                shell(guest, f"cat {MANAGED}/status; ls -ld {MANAGED}/*; ps | grep lighttpd")
                raise

        def verify_observer_cycle(port=8443):
            shell(guest, f'listener=$(revival-web-listener effective eth0 {LAN}) && '
                  f'tls=$(revival-web-tls effective {LAN} {port}) && '
                  f'cycle=$(revival-web-tls observer-cycle eth0 {LAN} "$(hostname)") && '
                  'test "$cycle" = "$listener ${tls##* }"')

        def replace_policy_during_cycle():
            fixture = "/tmp/revival-observer-cycle"
            shell(guest, f"mkdir -m 700 {fixture}")
            put_text(guest, f"{fixture}/stat", f"""#!/bin/sh
/bin/stat "$@" || exit
if [ ! -e {fixture}/replaced ]; then
    cp -p {STATE}/auto-port {STATE}/.cycle-test &&
        mv -Tf {STATE}/.cycle-test {STATE}/auto-port && touch {fixture}/replaced || exit 1
fi
""")
            shell(guest, f"chmod 700 {fixture}/stat && "
                  f"sed 's@^export PATH=@export PATH={fixture}:@' /usr/sbin/revival-web-tls >{fixture}/tls && "
                  f'/bin/sh {fixture}/tls observer-cycle eth0 {LAN} "$(hostname)"; '
                  f'test "$?" -eq 75 && test -f {fixture}/replaced')

        def tls_trials(owner, password, original_key):
            source = cert.read_bytes()
            status, initial = api("/api/tls", cookie=owner)
            assert status == 200 and initial["mode"] == "device" and initial["trial"] is None, (status, initial)
            assert initial["certificate"]["status"] == "valid"
            assert api("/api/tls")[0] in (401, 403)
            renew_code, renewed = api("/api/tls?action=renew", cookie=owner, payload={})
            assert renew_code == 200 and renewed["certificate"]["sha256"] != initial["certificate"]["sha256"], (renew_code, renewed)
            device_digest = shell(guest, f"sha256sum {STATE}/server.crt").splitlines()
            device_digest = next(line.split()[0] for line in device_digest if re.match(r"^[a-f0-9]{64} ", line))
            await_certificate(device_digest)
            owner = login(password)

            def external(label, ip):
                key = work / f"{label}.key"
                leaf = work / f"{label}.crt"
                subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1",
                                "-nodes", "-days", "7", "-subj", "/CN=Fixture external TLS",
                                "-addext", f"subjectAltName=IP:{ip}", "-addext", "basicConstraints=critical,CA:FALSE",
                                "-addext", "extendedKeyUsage=serverAuth", "-keyout", key, "-out", leaf],
                               check=True, capture_output=True)
                return leaf, key

            leaf, key = external("correct", LAN)
            other, wrong_key = external("wrong", "10.0.2.199")
            # Sign a zero-day fixture. The observer has already issued a valid certificate at this clock.
            csr, expired = work / "expired.csr", work / "expired.crt"
            subprocess.run(["openssl", "req", "-new", "-key", key, "-out", csr, "-subj", "/CN=Expired",
                            "-addext", f"subjectAltName=IP:{LAN}"], check=True, capture_output=True)
            subprocess.run(["openssl", "x509", "-req", "-in", csr, "-signkey", key, "-days", "0",
                            "-copy_extensions", "copy", "-out", expired], check=True, capture_output=True)
            endpoint = "/api/tls?action=import"
            bundle = leaf.read_bytes() + key.read_bytes()
            assert api(endpoint, cookie=owner, payload=bundle, foreign=True)[0] == 403
            assert api(endpoint, cookie=owner, payload=b"x" * 32769)[0] == 413
            for invalid in (leaf.read_bytes() + wrong_key.read_bytes(),
                            other.read_bytes() + wrong_key.read_bytes(), expired.read_bytes() + key.read_bytes()):
                assert api(endpoint, cookie=owner, payload=invalid) == (400, {"error": "invalid_identity"})
            shell(guest, f"test ! -e {STATE}/native-bundle.pem")
            status, staged = api(endpoint, cookie=owner, payload=bundle)
            assert status == 200 and staged["trial"] and not staged["trial"]["can_confirm"], (status, staged)
            token = {"token": staged["trial"]["token"]}
            assert api("/api/tls?action=confirm", cookie=owner, payload=token)[0] == 409
            assert api("/api/listener?action=trial", cookie=owner, payload={"port":9443, "bind":"auto"})[0] == 409
            # The runtime file is the validated canonical PEM, and only its digest is read.
            digests = shell(guest, f"sha256sum {MANAGED}/tls-candidate.pem")
            imported = next(line.split()[0] for line in digests.splitlines() if re.match(r"^[a-f0-9]{64} ", line))
            await_certificate(imported)
            cert.write_bytes(leaf.read_bytes())
            assert api("/api/tls", cookie=owner)[0] == 401
            owner = login(password)
            status, candidate = api("/api/tls", cookie=owner)
            assert status == 200 and candidate["mode"] == "imported" and candidate["trial"]["can_confirm"]
            confirmed = api("/api/tls?action=confirm", cookie=owner, payload=token)
            assert confirmed[0] == 200 and confirmed[1]["trial"] is None, confirmed
            shell(guest, f"test -f {STATE}/native-bundle.pem && "
                  f"ls -ldn {STATE}/native-bundle.pem | awk '$1==\"-rw-------\" && $2==1 && $3==0 && $4==0 {{ok=1}} END {{exit !ok}}' && "
                  f"test \"$(sha256sum {STATE}/native-bundle.pem | cut -d ' ' -f 1)\" = {imported}")
            shell(guest, f"revival-web-tls effective {SECOND_LAN} 8443 | "
                  f"grep -Fx 'device {STATE}/server.crt {device_digest}' && "
                  f"revival-web-tls effective {LAN} 8443 | "
                  f"grep -Fx 'imported {STATE}/native-bundle.pem {imported}' && "
                  f"test \"$(sha256sum {STATE}/native-bundle.pem | cut -d ' ' -f 1)\" = {imported}")
            status, rollback = api("/api/tls?action=restore", cookie=owner, payload={})
            assert status == 200 and rollback["trial"], (status, rollback)
            await_certificate(device_digest)
            cert.write_bytes(source)
            owner = login(password)
            saved = api("/api/tls?action=confirm", cookie=owner, payload={"token": rollback["trial"]["token"]})
            assert saved[0] == 200 and saved[1]["mode"] == "device" and saved[1]["trial"] is None, saved
            assert shell(guest, f"sha256sum {STATE}/server.key") == original_key
            shell(guest, f"test ! -e {STATE}/native-bundle.pem && test -f {STATE}/native-bundle.previous")
            status, rollback = api("/api/tls?action=restore", cookie=owner, payload={})
            assert status == 200 and 175 <= rollback["trial"]["seconds_left"] <= 184, (status, rollback)
            await_certificate(imported)
            # Shorten only the synthetic trial deadline. The worker still detects actual monotonic expiry.
            shell(guest, f"read -r now ignored </proc/uptime && now=${{now%%.*}} && "
                  f"awk -v end=\"$((now+5))\" '{{$7=end; print}}' {MANAGED}/tls-trial >{MANAGED}/tls-trial.short && "
                  f"chmod 0600 {MANAGED}/tls-trial.short && mv {MANAGED}/tls-trial.short {MANAGED}/tls-trial")
            await_certificate(device_digest)
            owner = login(password)
            assert api("/api/tls", cookie=owner)[1]["trial"] is None
            print("PASS ARM native TLS metadata, renewal, invalid/expired/key/SAN rejection, import, recovery and expiry")

        def native_ipv4_trial(password, previous_key):
            owner = login(password)
            status, before = api("/api/network", cookie=owner)
            assert status == 200 and before["native"] and before["can_trial"] and before["trial"] is None, before
            static = {"interface": "eth0", "address": SECOND_LAN, "prefix": 24,
                      "gateway": "10.0.2.2", "dns": "10.0.2.3"}
            start = "/api/network?action=trial"
            confirm = "/api/network?action=confirm"
            status, view = api(start, cookie=owner, payload=static)
            assert status == 200 and view["trial"]["url"] == f"https://{SECOND_LAN}:8443/", (status, view)
            token = {"token": view["trial"]["token"]}
            assert api("/api/admin", cookie=owner) == (200, {"result": "ok"})
            assert api("/api/session", alt=True) == (200, {"authenticated": False})
            assert api(confirm, cookie=owner, payload=token)[0] == 409
            assert api("/api/listener?action=trial", cookie=owner, payload={"bind": "auto", "port": 9443})[0] == 409
            assert api("/api/tls?action=renew", cookie=owner, payload={})[0] == 409
            for _ in range(8):
                shell(guest, "sleep 16")
            status, expired = api("/api/network", cookie=owner)
            assert status == 200 and expired["trial"] is None
            assert api("/api/session", alt=True)[0] == 0
            shell(guest, "test ! -e /var/lib/revival-state/network-static && ! pidof dropbear")
            print("PASS native IPv4 trial preserves the incumbent, excludes other web transitions and expires autonomously")

            status, view = api(start, cookie=owner, payload=static)
            assert status == 200 and view["trial"]["native"], (status, view)
            token = {"token": view["trial"]["token"]}
            candidate = login(password, alt=True)
            status, result = api(confirm, cookie=candidate, payload=token, alt=True)
            assert status == 200 and result["restart_required"] and result["saved"] == static, (status, result)
            shell(guest, "grep -Eq ' native$' /var/lib/revival-state/network-static && "
                  "test ! -s /root/.ssh/authorized_keys && test ! -s /etc/dropbear/host_key")
            guest.sendline("sync; reboot -f")
            guest.expect(r"Run /bin/sh as init process", timeout=55)
            guest.expect(r"# $", timeout=25)
            now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
            shell(guest, "mount -t proc proc /proc && mount -t sysfs sysfs /sys && mount -t tmpfs tmpfs /run && "
                  "mount -t tmpfs -o mode=1777,nosuid,nodev tmpfs /tmp && "
                  f"date -u -s '{now}' && hostname revival && /usr/sbin/revival-state start && "
                  "/etc/init.d/S36revival-accounts start && /etc/init.d/S40revival-network start && "
                  "/etc/init.d/S55revival-observer start")
            assert await_endpoint(SECOND_LAN)[1:4] == [SECOND_LAN, "10.0.2.0/24", "8443"]
            shell(guest, f"grep -qx 'eth0 {SECOND_LAN} static' /run/interface && ! pidof dropbear && "
                  "test ! -s /root/.ssh/authorized_keys && test ! -s /etc/dropbear/host_key")
            assert shell(guest, f"sha256sum {STATE}/server.key") == previous_key
            owner = login(password, alt=True)
            status, confirmed = api("/api/network", cookie=owner, alt=True)
            assert status == 200 and confirmed["saved"] == static and not confirmed["restart_required"], confirmed
            shell(guest, "/etc/init.d/S55revival-observer stop && /etc/init.d/S40revival-network stop")
            print("PASS authenticated IPv4 confirmation only from the candidate socket and normal static reboot without SSH")

        try:
            guest.expect(r"# $")
            now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
            shell(guest, "mount -t proc proc /proc && mount -t sysfs sysfs /sys && mount -t tmpfs tmpfs /run && "
                  "mount -t tmpfs -o mode=1777,nosuid,nodev tmpfs /tmp && "
                  f"/usr/sbin/revival-state start && date -u -s '{now}' && "
                  "/etc/init.d/S36revival-accounts start")
            if args.autonomous:
                shell(guest, "test ! -s /root/.ssh/authorized_keys && test ! -s /etc/dropbear/host_key && "
                      "hostname revival && /etc/init.d/S55revival-observer start && sleep 2 && "
                      f"test ! -e {MANAGED}/endpoint && test ! -e {STATE} && "
                      "/etc/init.d/S40revival-network start")
                first = await_endpoint(LAN)
                assert first[1:4] == [LAN, "10.0.2.0/24", "8443"], first
                alias = first[4]
                assert re.fullmatch(r"revival-[0-9a-f]{12}\.local", alias)
                shell(guest, f"grep -qx 'eth0 {LAN} dhcp' /run/interface && ! pidof dropbear && "
                      "test -z \"$(find /run/revival-observer.* -name device-ca.key)\"")
                pem = re.search(r"-----BEGIN CERTIFICATE-----.+?-----END CERTIFICATE-----",
                                shell(guest, f"cat {STATE}/device-ca.crt"), re.S)
                assert pem
                cert.write_text(pem.group() + "\n")
                pem = re.search(r"-----BEGIN CERTIFICATE-----.+?-----END CERTIFICATE-----",
                                shell(guest, f"cat {STATE}/server.crt"), re.S)
                assert pem
                leaf = work / "device-server.crt"
                leaf.write_text(pem.group() + "\n")
                subprocess.run(["openssl", "verify", "-x509_strict", "-verify_ip", LAN,
                                "-CAfile", cert, leaf], check=True, capture_output=True)
                original_key = shell(guest, f"sha256sum {STATE}/server.key")
                assert api("/api/session", hostname="revival.local") == (200, {"authenticated": False})
                assert api("/api/session", hostname=alias) == (200, {"authenticated": False})
                cookie = login("admin", default=True)
                new_password = secrets.token_urlsafe(18)
                assert api("/api/session?action=password", payload={"current_password": "admin",
                           "new_password": new_password}, cookie=cookie) == (200, {"authenticated": False})
                print("PASS first HTTPS boot over actual DHCP without PC or SSH keys, strict X.509 and both DNS SANs")
                if args.observer_cycle:
                    verify_observer_cycle()
                    replace_policy_during_cycle()
                    verify_observer_cycle()
                    print("PASS shared observer selection and fallback after concurrent policy replacement")

                if args.native_ipv4:
                    native_ipv4_trial(new_password, original_key)
                    return
                if args.tls_trial:
                    tls_trials(login(new_password), new_password, original_key)
                    shell(guest, "/etc/init.d/S55revival-observer stop && "
                          "revival-web-tls recover-device | grep -Fx '{\"recovered\":true}'")
                    return
                if args.listener_trial:
                    owner = login(new_password)
                    assert api("/api/listener", cookie=owner) == (200, {"port": 8443, "bind": "auto", "trial": None})
                    default = api("/api/listener?action=trial", cookie=owner,
                                  payload={"port": 6881, "bind": "auto"})
                    assert default == (409, {"error": "peer_range_conflict"}), default
                    settings = "/var/lib/revival-state/rtorrent-settings"
                    preferences = "/var/lib/revival-state/rtorrent-preferences"

                    def persist_peer_range():
                        shell(guest, "umask 077; "
                              f"printf 'upload_kib\\t0\\ndownload_kib\\t0\\nlisten_port\\t9438\\n' >{settings} && "
                              "printf 'download_subdir\\t\\nupload_slots\\t0\\ndownload_slots\\t0\\n"
                              f"listen_port_end\\t9450\\nbind_interface\\tauto\\nmax_connections\\t0\\nsession_subdir\\t\\n' >{preferences} "
                              "&& ! pidof rtorrent")

                    persist_peer_range()
                    saved = api("/api/listener?action=trial", cookie=owner,
                                payload={"port": 9443, "bind": "auto"})
                    assert saved == (409, {"error": "peer_range_conflict"}), saved
                    shell(guest, f"printf 'invalid\\n' >>{preferences}")
                    invalid = api("/api/listener?action=trial", cookie=owner,
                                  payload={"port": 9443, "bind": "auto"})
                    assert invalid == (503, {"error": "peer_policy_unavailable"}), invalid
                    shell(guest, f"rm {settings} {preferences}")
                    rejected = api("/api/listener?action=trial", cookie=owner, payload={"port": 9443, "bind": "eth1"})
                    assert rejected == (400, {"error": "bind_not_on_current_lan"}), rejected
                    status, view = api("/api/listener?action=trial", cookie=owner, payload={"port": 9443, "bind": "eth0"})
                    assert status == 200 and view["trial"]["port"] == 9443, (status, view)
                    token = view["trial"]["token"]
                    assert api("/api/listener?action=confirm", cookie=owner, payload={"token": token})[0] == 409
                    await_endpoint(LAN, 9443)
                    if args.observer_cycle:
                        verify_observer_cycle(9443)
                    assert api("/api/session")[0] == 0
                    owner = login(new_password, alt=True)
                    persist_peer_range()
                    conflicted = api("/api/listener?action=confirm", cookie=owner,
                                     payload={"token": token}, alt=True)
                    assert conflicted == (409, {"error": "peer_range_conflict"}), conflicted
                    shell(guest, f"rm {settings} {preferences}")
                    print("PASS stored BitTorrent ranges block HTTPS trial and confirmation with rTorrent stopped")
                    confirmed = api("/api/listener?action=confirm", cookie=owner, payload={"token": token}, alt=True)
                    assert confirmed == (200, {"port": 9443, "bind": "eth0", "trial": None}), confirmed
                    shell(guest, f"grep -qx '9443 eth0' {STATE}/auto-port")
                    status, view = api("/api/listener?action=trial", cookie=owner, alt=True,
                                       payload={"port": 8443, "bind": "auto"})
                    assert status == 200 and view["trial"]["port"] == 8443, (status, view)
                    await_endpoint(LAN, 8443)
                    for _ in range(4):
                        shell(guest, "sleep 16")
                    await_endpoint(LAN, 9443)
                    assert api("/api/session")[0] == 0
                    owner = login(new_password, alt=True)
                    assert api("/api/listener", cookie=owner, alt=True) == confirmed
                    shell(guest, f"grep -qx '9443 eth0' {STATE}/auto-port && /etc/init.d/S55revival-observer stop")
                    print("PASS authenticated candidate confirmation, persisted port/bind, and automatic expiry rollback")
                    return

                shell(guest, "/etc/init.d/S40revival-network stop && sleep 2 && "
                      f"test ! -e /run/interface && ifconfig eth0 {SECOND_LAN} netmask 255.255.255.128 up && "
                      f"(umask 077; printf 'eth0 {SECOND_LAN} dhcp\\n' > /run/interface)")
                second = await_endpoint(SECOND_LAN)
                assert second[2:] == ["10.0.2.0/25", "8443", alias], second
                assert api("/api/session")[0] == 0
                assert api("/api/session", alt=True, hostname=alias) == (200, {"authenticated": False})
                assert api("/api/session?action=login", alt=True,
                           payload={"username": "admin", "password": new_password})[0] == 200
                assert original_key == shell(guest, f"sha256sum {STATE}/server.key")
                print("PASS address and subnet replacement fixture, unchanged TLS CA/key and existing password")

                shell(guest, "REVIVAL_NETWORK_INTERFACE=eth0 REVIVAL_NETWORK_PROTOCOL=link-local "
                      f"interface=eth0 ip={LINK_LOCAL} /bin/busybox sh /etc/revival/network-event config")
                fallback = await_endpoint(LINK_LOCAL)
                assert fallback[2:] == ["169.254.0.0/16", "8443", alias], fallback
                assert api("/api/session", alt=True)[0] == 0
                shell(guest, "/etc/init.d/S55revival-observer stop && ! pidof lighttpd admin-broker && "
                      f"test ! -e {MANAGED}/endpoint")
                print("PASS link-local event-to-HTTPS binding in ARM fixture and orderly stop")
                return

            shell(guest, "ip link set lo up && ip link set eth0 up && "
                  f"ip addr add {LAN}/24 dev eth0")
            try:
                shell(guest, f"revival-web-provision initial {LAN} 10.0.2.2/32")
            except RuntimeError:
                shell(guest, "ls -ldn /etc/passwd /etc/group /etc/shadow /run/revival-accounts/* "
                      "/run/revival-smb/*; grep '/etc/' /proc/self/mountinfo; id admin; revival-accounts get")
                raise
            pem = re.search(r"-----BEGIN CERTIFICATE-----.+?-----END CERTIFICATE-----",
                            shell(guest, f"cat {STATE}/server.crt"), re.S)
            assert pem
            cert.write_text(pem.group() + "\n")
            launch()
            verify_dashboard_assets()
            if args.history_actions:
                history_actions()
                BASIC["stop"](guest)
                return
            assert api("/api/session") == (200, {"authenticated": False})
            assert api("/api/telemetry")[0] == 401
            assert api("/api/telemetry?workload=1")[0] == 401
            assert api("/api/config?domain=system")[0] in (401, 403)
            assert api("/api/session?action=login", payload={"username": "admin", "password": "admin"}, foreign=True)[0] == 403
            assert api("/api/session?action=login", payload={"username": "admin", "password": "invalid-fixture"})[0] == 401
            old = login("admin", default=True)
            peer = login("admin", default=True)
            assert api("/api/admin", cookie=old) == (200, {"result": "ok"})
            assert api("/api/telemetry", cookie=old)[0] == 200
            assert api("/api/telemetry?workload=unexpected", cookie=old)[0] == 400
            shell(guest, "/usr/sbin/revival-storage-maintenance start && "
                  "test -s /run/revival-storage-maintenance/workload.json")
            status, sample = api("/api/telemetry?workload=1", cookie=old)
            assert status == 200 and sample["storage_workload"]["schema"] == 1, sample
            assert api("/api/telemetry", cookie=old)[1]["storage_workload"] is None
            assert api("/api/accounts")[0] in (401, 403)
            status, accounts = api("/api/accounts", cookie=old)
            assert status == 200 and accounts["initialized"] and accounts["published"]
            assert accounts["users"] == [{"name": "admin", "uid": 3000, "gid": 65534, "password_configured": True}]
            action = "/api/accounts?action=account-lock"
            lock = {"name": "admin", "revision": accounts["revision"]}
            assert api(action, payload=lock, cookie=old, foreign=True)[0] == 403
            assert api(action, payload=lock, cookie=old) == (409, {"error": "last_admin"})
            assert api("/api/telemetry", cookie=old + "; " + old)[0] == 401
            print("PASS unique TLS identity, native initial login, cookie flags, origin and API boundary")
            password = secrets.token_urlsafe(18)
            changed = {"current_password": "admin", "new_password": password}
            assert api("/api/session?action=password", payload=changed, cookie=old) == (200, {"authenticated": False})
            assert api("/api/admin", cookie=old)[0] == 401
            assert api("/api/admin", cookie=peer)[0] == 401
            new = login(password)
            assert api("/api/session?action=logout", payload={}, cookie=new) == (200, {"authenticated": False})
            assert api("/api/telemetry", cookie=new)[0] == 401
            print("PASS native password change, old credential rejection and logout")

            # Reload the server and check simultaneous certificate and password lanes.
            BASIC["stop"](guest)
            put_text(guest, f"{STATE}/client-ca.crt", (work / "ca.crt").read_text())
            fingerprint = subprocess.check_output(["openssl", "x509", "-in", work / "client.crt",
                                                    "-noout", "-sha256", "-fingerprint"], text=True)
            pin = fingerprint.split("=", 1)[1].strip().replace(":", "").lower()
            put_text(guest, f"{STATE}/admin-client.sha256", pin + "\n")
            shell(guest, f"chmod 0600 {STATE}/client-ca.crt {STATE}/admin-client.sha256 && "
                  f"revival-web-provision existing {LAN} 10.0.2.2/32 8443 9443")
            launch()
            if not args.linked_samba:
                assert api("/api/session?action=login", payload={"username": "admin", "password": "admin"})[0] == 401
            assert api("/api/admin", alt=True, certificate=True) == (200, {"result": "ok"})
            status, accounts = api("/api/accounts", alt=True, certificate=True)
            assert status == 200 and accounts["published"]
            create_group = "/api/accounts?action=group-create"
            payload = {"name": "fixture", "revision": accounts["revision"]}
            status, changed_accounts = api(create_group, payload=payload, alt=True, certificate=True)
            assert status == 200 and changed_accounts["groups"][-1]["name"] == "fixture"
            cli = shell(guest, "revivalctl accounts get")
            assert json.loads(next(line for line in cli.splitlines() if line.startswith("{"))) == changed_accounts
            assert api(create_group, payload=payload, alt=True, certificate=True) == (409, {"error": "revision_conflict"})
            assert api("/api/accounts", alt=True)[0] == 0
            assert api("/api/admin", alt=True)[0] == 0
            assert api("/api/session", alt=True, certificate=True)[0] == 404
            verify_dashboard_assets(alt=True, certificate=True)
            current = login(password)
            assert api("/api/admin", cookie=current) == (200, {"result": "ok"})
            shell(guest, "mv /run/revival-accounts/published /run/revival-accounts/fixture-held")
            assert api("/api/admin", cookie=current)[0] == 401
            assert api("/api/session", cookie=current)[0] == 503
            assert api("/api/admin", alt=True, certificate=True) == (200, {"result": "ok"})
            status, accounts = api("/api/accounts", alt=True, certificate=True)
            assert status == 200 and not accounts["published"]
            shell(guest, "mv /run/revival-accounts/fixture-held /run/revival-accounts/published")
            action = "/api/accounts?action=group-remove"
            payload = {"name": "fixture", "revision": accounts["revision"]}
            status, changed_accounts = api(action, payload=payload, cookie=current)
            assert status == 200 and [group["name"] for group in changed_accounts["groups"]] == ["revival-admin"]
            assert api("/api/session", cookie=current)[1]["authenticated"]
            status, new_accounts = api("/api/accounts?action=account-create", cookie=current,
                                       payload={"name": "fixture-user", "revision": changed_accounts["revision"]})
            assert status == 200
            fixture_password = secrets.token_hex(18)
            status, configured = api("/api/accounts?action=account-password", cookie=current,
                                     payload={"name": "fixture-user", "password": fixture_password,
                                              "revision": new_accounts["revision"]})
            assert status == 200
            assert api("/api/accounts", cookie=current) == (200, configured)
            print("PASS account and group edits retain the administrator session, revision conflicts and CLI parity")
            if args.linked_samba:
                linked_web_password(password)
            else:
                files_session = login(fixture_password, username="fixture-user", administrator=False)
                assert api("/api/session", cookie=files_session)[1]["administrator"] is False
                assert api("/api/files")[0] == 401
                assert api("/api/files", cookie=files_session) == (200, [])
                assert api("/api/files?action=delete", payload={}, cookie=files_session, foreign=True)[0] == 403
                for route in ("/api/admin", "/api/telemetry", "/api/accounts", "/api/share-permissions",
                              "/api/config?domain=system", "/api/listener"):
                    assert api(route, cookie=files_session)[0] in (401, 403), route
                print("PASS files-only session cannot access administrator APIs")
                if args.files_samba:
                    file_mutations(current, files_session, fixture_password)
                    configured = api("/api/accounts", cookie=current)[1]
                members_action = "/api/accounts?action=group-members"
                payload = {"name": "revival-admin", "revision": configured["revision"], "members": ["admin", "fixture-user"]}
                status, promoted = api(members_action, payload=payload, cookie=current)
                assert status == 200
                temporary_admin = login(fixture_password, username="fixture-user")
                payload.update(revision=promoted["revision"], members=["admin"])
                assert api(members_action, payload=payload, cookie=current)[0] == 200
                assert api("/api/admin", cookie=temporary_admin)[0] == 401
                assert api("/api/admin", cookie=current)[0] == 200
                print("PASS removing the administrator role revokes that account's session")

            # Exercise a valid full registry without dozens of identical CRUD calls.
            names = [f"test-member-{i:012d}" for i in range(2, 32)]
            put_text(guest, "/run/fixture-passwd", "".join(
                f"{name}:x:{3000+i}:65534:Revival account:/:/bin/false\n" for i, name in enumerate(names, 2)))
            put_text(guest, "/run/fixture-shadow", "".join(f"{name}:!:1:0:99999:7:::\n" for name in names))
            shell(guest, "rm /run/revival-accounts/published && "
                  "cd /var/lib/revival-state/accounts && "
                  "cat /run/fixture-passwd >>passwd && cat /run/fixture-shadow >>shadow && "
                  "members=$(awk -F: '{printf \"%s%s\", sep, $1; sep=\",\"}' passwd) && "
                  f"for gid in $(seq {3103 if args.files_samba else 3102} 3115); do printf 'test-group-%s:x:%s:%s\\n' "
                  "\"$gid\" \"$gid\" \"$members\"; done >>group && cd / && "
                  "/etc/init.d/S36revival-accounts start")
            status, full = api("/api/accounts", alt=True, certificate=True)
            assert status == 200 and full["published"] and len(full["users"]) == 32
            assert len(full["groups"]) == 15 and full["groups"][-1]["members"] == ["admin", "fixture-user", *names]
            assert len(json.dumps(full)) > 8192
            print("PASS a full bounded group registry survives publication and HTTPS transport")
            BASIC["stop"](guest)
            print("PASS listener restart, simultaneous mTLS, and fail-closed missing native projection")

            shell(guest, "/etc/init.d/S36revival-accounts start && "
                  f"revival-web-provision existing {LAN} 10.0.2.99/32 9443")
            launch(9443)
            assert api("/api/session", alt=True)[0] == 403
            assert api("/login.html", alt=True)[0] == 403
            BASIC["stop"](guest)
            print("PASS native configured port and denial outside the permitted LAN source")
        finally:
            guest.close(force=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("qemu", "kernel", "dtb", "dtc", "disk", "log"):
        parser.add_argument("--" + option, type=Path, required=True)
    parser.add_argument("--autonomous", action="store_true")
    parser.add_argument("--listener-trial", action="store_true")
    parser.add_argument("--native-ipv4", action="store_true")
    parser.add_argument("--linked-samba", action="store_true", help="also exercise Samba with the matching access overlay")
    parser.add_argument("--files-samba", action="store_true", help="also exercise scoped files on synthetic RAID members")
    parser.add_argument("--tls-trial", action="store_true")
    parser.add_argument("--observer-cycle", action="store_true",
                        help="also check the shared observer selection on an image that supports it")
    parser.add_argument("--history-actions", action="store_true",
                        help="focus on cookie authorization and scoped log and storage-history clearing")
    parser.add_argument("--dashboard-public", type=Path, help="compare installed dashboard assets with a staged directory")
    args = parser.parse_args()
    args.autonomous = args.autonomous or args.listener_trial or args.tls_trial or args.native_ipv4 or args.observer_cycle
    if args.history_actions and (args.autonomous or args.files_samba or args.linked_samba):
        parser.error("--history-actions runs as a focused test without other scenarios")
    with TemporaryDirectory(prefix="revival-native-http-") as directory:
        with args.disk.open("rb") as file:
            before = file_digest(file, "sha256").digest()
        test(args, Path(directory))
        with args.disk.open("rb") as file:
            assert file_digest(file, "sha256").digest() == before
