#!/usr/bin/env python3
"""Prove the RC7-format legacy state to native HTTPS transition on a synthetic ARM snapshot."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import http.cookies
import json
import os
from pathlib import Path
import re
import runpy
import secrets
import shlex
import subprocess
from tempfile import TemporaryDirectory
import time

import pexpect

HERE = Path(__file__).resolve().parent
BASIC = runpy.run_path(str(HERE / "test-image-qemu.py"))
shell, put_text, free_port = (BASIC[name] for name in ("shell", "put_text", "free_port"))
LAN = "10.0.2.15"
CANDIDATE = "10.0.2.18"
OBS = "/var/lib/revival-state/observer"
SMB = "/var/lib/revival-state/samba"
MANAGED = "/run/revival-observer-service"
AMULE_PAYLOAD = "/run/revival-apps/amule/payload"
AMULE_STATE = "/var/lib/revival-state/apps/data/amule"


def materialized_amule(guest):
    output = shell(guest, f"revival-apps materialize amule && sha256sum {AMULE_PAYLOAD}/bin/amuled && "
                   f"cat {AMULE_PAYLOAD}/.asset-revision")
    engine = re.search(r"^([0-9a-f]{64})[^\S\r\n]+\S+/amuled\r*$", output, re.M)
    revision = re.search(r"^([0-9a-f]{64})\r*$", output, re.M)
    assert engine and revision, output
    return engine[1], revision[1]


def verify(args, work):
    BASIC["issue_certificates"](work, administrator_test=True, extra_server_ip=LAN)
    ports = {8443: free_port(), 9443: free_port(), 9543: free_port()}
    net = "user,id=lab,restrict=on," + ",".join(
        f"hostfwd=tcp:127.0.0.1:{local}-:{remote}" for remote, local in ports.items())
    if args.native_ipv4:
        candidate_forward = free_port()
        net += f",hostfwd=tcp:127.0.0.1:{candidate_forward}-{CANDIDATE}:9543"
    tree = subprocess.check_output([args.dtc, "-q", "-I", "dtb", "-O", "dts", args.dtb], text=True)
    assert tree.count("\tchosen {") == 1 and "rng-seed" not in tree
    tree = tree.replace("\tchosen {", f"\tchosen {{\n\t\trng-seed = [{os.urandom(64).hex(' ')}];")
    dtb = work / "seeded.dtb"
    subprocess.run([args.dtc, "-q", "-I", "dts", "-O", "dtb", "-o", dtb, "-"], input=tree, text=True, check=True)
    command = ["-M", "versatilepb", "-cpu", "arm926", "-m", "256", "-nographic", "-no-reboot",
               "-audio", "none", "-monitor", "none", "-snapshot", "-kernel", str(args.kernel),
               "-dtb", str(dtb), "-drive", f"file={args.disk},if=scsi,format=raw",
               "-append", "console=ttyAMA0,115200 root=/dev/sda1 rootwait ro rootflags=noload init=/bin/sh panic=-1",
               "-netdev", net, "-device", "rtl8139,netdev=lab,romfile="]
    if args.amule_profile:
        for label in ("first", "second"):
            member = work / f"raid-{label}.raw"
            with member.open("xb") as file:
                file.truncate(256 * 1024**2)
            command += ["-drive", f"file={member},if=scsi,format=raw"]
    headers = work / "headers"
    native_ca = work / "native-ca.crt"

    def request(path, *, port=8443, owner=False, cookie=None, body=None, candidate=False, origin=None, position=None,
                method=None):
        target = CANDIDATE if candidate else LAN
        forward = candidate_forward if candidate else ports[port]
        site = f"https://{target}:{port}"
        curl = ["curl", "--noproxy", "*", "-sS", "--max-time", "9", "--cacert",
                str(work / "ca.crt" if owner else native_ca), "--connect-to", f"{target}:{port}:127.0.0.1:{forward}",
                "-w", "\n%{http_code}"]
        if path == "/api/session?action=login":
            curl += ["-D", str(headers)]
        if method:
            curl += ["--request", method]
        if owner:
            curl += ["--cert", str(work / "client.crt"), "--key", str(work / "client.key")]
        if cookie:
            curl += ["--cookie", cookie]
        if position is not None:
            curl += ["-H", f"X-Revival-Update: {position}"]
        payload = None
        if body is not None:
            binary = isinstance(body, bytes)
            media_type = "application/octet-stream" if binary else "application/json"
            payload = body if binary else json.dumps(body).encode()
            curl += ["-H", f"Content-Type: {media_type}", "-H", f"Origin: {origin or site}",
                     "-H", "X-Revival-Admin: 1", "--data-binary", "@-"]
        reply = subprocess.run([*curl, site + path], input=payload, capture_output=True, timeout=12)
        if reply.returncode:
            return 0, {}
        body, _, status = reply.stdout.decode().rpartition("\n")
        return int(status), json.loads(body) if body.startswith("{") else {}

    def asset_reply(path, cookie=None):
        curl = ["curl", "--noproxy", "*", "-sS", "--max-time", "9", "--cacert", str(native_ca),
                "--connect-to", f"{LAN}:8443:127.0.0.1:{ports[8443]}", "-D", "-"]
        if cookie:
            curl += ["--cookie", cookie]
        reply = subprocess.check_output([*curl, f"https://{LAN}:8443" + path], timeout=12)
        header, _, body = reply.partition(b"\r\n\r\n")
        status, *fields = header.decode("ascii").split("\r\n")
        response_headers = {}
        for field in fields:
            key, _, value = field.partition(":")
            response_headers.setdefault(key.lower(), []).append(value.strip())
        return int(status.split()[1]), response_headers, body

    def login(name, password, port=8443):
        status, body = request("/api/session?action=login", port=port,
                               body={"username": name, "password": password})
        assert status == 200 and body["authenticated"] and body["username"] == name, (status, body)
        assert body["default_password"] == (name == "admin" and password == "admin")
        output = http.cookies.SimpleCookie()
        output.load(re.search(r"^Set-Cookie: (.*)$", headers.read_text(), re.M | re.I)[1])
        token = output["__Host-revival-session"]
        return f"{token.key}={token.value}"

    with args.log.open("w") as log:
        guest = pexpect.spawn(str(args.qemu), command, timeout=45, encoding="utf-8", codec_errors="replace")
        guest.logfile_read = log

        def secret(path, value):
            previous = guest.logfile_read
            guest.logfile_read = None
            try:
                put_text(guest, path, value)
            finally:
                guest.logfile_read = previous

        def await_port(port, profile="any"):
            uid_option = "-v uid=$(id -u revival-web)" if profile == "native" else "-v uid=0"
            condition = (
                f"awk {uid_option} -v endpoint=0F02000A:{port:04X} "
                "'$2==endpoint && $4==\"0A\" && (!uid || $8==uid) {ok=1} END {exit !ok}' /proc/net/tcp")
            if profile == "native":
                condition += f" && grep -q '^eth0 {LAN} [0-9./]* {port} ' {MANAGED}/endpoint"
            try:
                shell(guest, f"for step in $(seq 22); do {condition} && break; sleep 1; done; {condition}")
            except RuntimeError:
                shell(guest, f"cat {MANAGED}/status; cat /proc/net/tcp; ls -ld {MANAGED}/*")
                raise

        try:
            guest.expect(r"# $")
            now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
            shell(guest, "mount -t proc proc /proc && mount -t sysfs sysfs /sys && "
                  "mount -t tmpfs -o mode=0755,nosuid,nodev tmpfs /run && "
                  "mount -t tmpfs -o mode=1777,nosuid,nodev tmpfs /tmp && "
                  f"revival-state start && date -u -s '{now}' && hostname revival && "
                  "/etc/init.d/S36revival-accounts start && /etc/init.d/S40revival-network start && "
                  f"umask 077 && mkdir -p {OBS} {SMB}/private {SMB}/state /run/revival-smb/state && "
                  "mkdir -m 0755 /run/fixture-share && touch /run/fixture-share/legacy-sample")
            shell(guest, f"for i in $(seq 20); do grep -qx 'eth0 {LAN} dhcp' /run/interface && break; sleep 1; done; "
                  f"grep -qx 'eth0 {LAN} dhcp' /run/interface && test ! -e /var/lib/revival-state/accounts")
            for src, dest in (("server.crt", "server.crt"), ("server.key", "server.key"), ("ca.crt", "client-ca.crt")):
                secret(f"{OBS}/{dest}", (work / src).read_text())
            pin = subprocess.check_output(["openssl", "x509", "-in", work / "client.crt",
                                           "-sha256", "-fingerprint", "-noout"], text=True)
            put_text(guest, f"{OBS}/admin-client.sha256", pin.split("=", 1)[1].strip().replace(":", "").lower() + "\n")
            put_text(guest, f"{OBS}/autostart", LAN + "\n")
            shell(guest, f"chmod 0600 {OBS}/* && /etc/init.d/S55revival-observer start")
            await_port(8443)
            assert request("/api/admin", owner=True) == (200, {"result": "ok"})
            assert request("/api/session", owner=True)[0] == 404

            config = "/run/migration-smb.conf"
            shell(guest, f"umask 077 && sed -e 's|^    private dir = .*|    private dir = {SMB}/private|' "
                  f"-e 's|^    state directory = .*|    state directory = {SMB}/state|' "
                  f"-e 's|^    path = .*|    path = /run/fixture-share|' /etc/revival/smb-read-only.conf >{config}")
            owner_password = secrets.token_urlsafe(18)
            secret("/run/smb-password", owner_password + "\n" + owner_password + "\n")
            secret("/run/smb-owner.auth", f"username = revival\npassword = {owner_password}\n")
            shell(guest, f"smbpasswd -c {config} -s -a revival </run/smb-password && rm /run/smb-password")
            if args.collision:
                status, policy = request("/api/access", owner=True)
                assert status == 200
                smb_admin_password = secrets.token_urlsafe(18)
                status, users = request("/api/access?action=create", owner=True,
                                        body={"name": "admin", "permission": "read", "password": smb_admin_password,
                                              "revision": policy["revision"]})
                assert status == 200 and users["users"][0]["name"] == "admin", (status, users)
                secret("/run/smb-admin.auth", f"username = admin\npassword = {smb_admin_password}\n")

            shell(guest, f"revival-access --render {config} && /usr/sbin/smbd -D -s {config} "
                  f"--option=interfaces={LAN} && sleep 1 && pidof smbd >/run/legacy-smb.pid")
            shell(guest, f"sha256sum {OBS}/autostart {OBS}/server.crt {OBS}/server.key {OBS}/client-ca.crt "
                  f"{OBS}/admin-client.sha256 {SMB}/private/passdb.tdb >/run/legacy.sha256")
            migrate_default = f"revival-web-provision migrate {LAN} 10.0.2.0/24 8443"
            migrate = migrate_default + " 9443"
            legacy = (f"test ! -e {OBS}/native && test ! -e /var/lib/revival-state/accounts && "
                      "sha256sum -c /run/legacy.sha256")
            settings = "/var/lib/revival-state/rtorrent-settings"
            preferences = "/var/lib/revival-state/rtorrent-preferences"
            shell(guest, "umask 077; "
                  f"printf 'upload_kib\\t0\\ndownload_kib\\t0\\nlisten_port\\t9438\\n' >{settings} && "
                  "printf 'download_subdir\\t\\nupload_slots\\t0\\ndownload_slots\\t0\\n"
                  f"listen_port_end\\t9450\\nbind_interface\\tauto\\nmax_connections\\t0\\nsession_subdir\\t\\n' >{preferences} && "
                  f"! {migrate} >/run/migration.error 2>&1 && grep -q 'overlaps the saved BitTorrent peer range' "
                  f"/run/migration.error && {legacy} && rm {settings} {preferences}")

            def occupy_fallback(port=9443):
                shell(guest, f"(/usr/sbin/dropbear -F -s -p {LAN}:{port} -r /run/migration.hostkey "
                      " </dev/null >/run/migration-port.log 2>&1 & echo $! >/run/migration-port.pid)")
                await_port(port)

            def release_fallback():
                shell(guest, "kill -TERM $(cat /run/migration-port.pid) && "
                      "for step in $(seq 10); do kill -0 $(cat /run/migration-port.pid) 2>/dev/null || break; sleep 1; done; "
                      "! kill -0 $(cat /run/migration-port.pid) 2>/dev/null")

            shell(guest, "dropbearkey -t ed25519 -f /run/migration.hostkey >/dev/null")
            occupy_fallback()
            shell(guest, f"! {migrate} >/run/migration.error 2>&1 && grep -q 'port is already in use' "
                  f"/run/migration.error && {legacy}")
            assert request("/api/admin", owner=True) == (200, {"result": "ok"})
            release_fallback()
            if args.collision:
                shell(guest, f"! {migrate} && {legacy}")
                name, password = "owner", secrets.token_urlsafe(18)
                secret("/run/migration-password", password + "\n")
                shell(guest, f"{migrate} {name} </run/migration-password && rm /run/migration-password")
            elif args.app_bundle or args.system_update:
                name, password = "admin", "admin"
                shell(guest, migrate)
            else:
                name, password = "admin", "admin"
                shell(guest, migrate_default)
                shell(guest, f"grep -qx '0' {OBS}/native/mtls-port && "
                      "/etc/init.d/S55revival-observer stop && /etc/init.d/S55revival-observer start")
                await_port(8443, "native")
                assert request("/api/admin", owner=True, port=9443)[0] == 0
                shell(guest, "! revival-web-listener mtls 8443 && "
                      "revival-web-listener mtls 9443 | grep -Fxq '{\"mtls_port\":9443}'")
            # A socket may become occupied between provisioning and restart.
            if not (args.app_bundle or args.system_update):
                occupy_fallback()
            shell(guest, f"sha256sum -c /run/legacy.sha256 && grep -qx '8443 auto' {OBS}/native/auto-port && "
                  f"grep -qx '9443' {OBS}/native/mtls-port && "
                  "/etc/init.d/S55revival-observer stop && /etc/init.d/S55revival-observer start")
            await_port(8443, "native")
            pem = re.search(r"-----BEGIN CERTIFICATE-----.+?-----END CERTIFICATE-----",
                            shell(guest, f"cat {OBS}/native/device-ca.crt"), re.S)
            assert pem
            native_ca.write_text(pem.group() + "\n")
            cookie = login(name, password)
            if args.system_update:
                api = "/api/system-update"
                assert request(api)[0] in {401, 403}
                status, result = request(api, cookie=cookie)
                assert status == 200 and result["capable"] is False
                assert request(api + "?action=begin", cookie=cookie, body={"size": 8}) == (
                    503, {"error": "maintenance_boot_unavailable"})
                # The stock SCSI HTTPS fixture has no maintenance initramfs.
                # Substitute only the verifier and the power action here.
                put_text(guest, "/run/update-verifier", "#!/bin/sh\n"
                         '[ "$1" = prepare ] && [ "$(cat "$2")" = verified ] &&\n'
                         '    : >"$3/release.json" && printf "REVIVAL_SAMBA_FORMATS 2 2\\n"\n')
                put_text(guest, "/run/update-power", "#!/bin/sh\n"
                         '[ "$1" = reboot ] && [ -f /var/lib/revival-state/system-update/request ] || exit 2\n'
                         'printf called >/run/update-power-called\nexit 1\n')
                shell(guest, "chmod 0700 /run/update-verifier /run/update-power && "
                      "mount --bind /run/update-verifier /usr/libexec/revival/usb-release-rescue && "
                      "mount --bind /run/update-power /usr/sbin/revival-orderly-power && "
                      "umask 077; printf 'revival-system-update-v1\n' >/dev/.revival-usb-maintenance-supported")
                status, state = request(api + "?action=begin", cookie=cookie, body={"size": 8})
                if status != 200:
                    shell(guest, "ls -lan /var/lib/revival-state/system-update/ /run/revival-system-update/; "
                          "sh -x /usr/sbin/revival-system-update begin 8; true")
                assert status == 200 and state["phase"] == "uploading", (status, state)
                token = state["token"]
                chunk = api + "?action=chunk"
                assert request(chunk, cookie=cookie, body=b"veri", position=token + ":0",
                               origin="https://invalid.example")[0] == 403
                assert request(chunk, cookie=cookie, body=b"veri", position=token + ":01")[0] == 400
                assert request(chunk, cookie=cookie, body=b"veri", position=token + ":1") == (
                    409, {"error": "upload_offset_conflict"})
                assert request(chunk, cookie=cookie, body=b"veri", position=token + ":0")[1]["bytes"] == 4
                assert request(api + "?action=verify", cookie=cookie, body={"token": token}) == (
                    409, {"error": "upload_incomplete"})
                assert request(chunk, cookie=cookie, body=b"fied", position=token + ":4")[1]["bytes"] == 8
                assert request(api + "?action=verify", cookie=cookie, body={"token": token})[0] == 202
                for _ in range(20):
                    if request(api, cookie=cookie)[1]["phase"] == "ready":
                        break
                    time.sleep(.25)
                else:
                    raise AssertionError("verified update never became ready")
                status, result = request(api + "?action=arm", cookie=cookie, body={"token": token})
                assert status == 202, (status, result)
                for _ in range(20):
                    if request(api, cookie=cookie)[1]["phase"] == "shutdown_failed":
                        break
                    time.sleep(.25)
                else:
                    raise AssertionError("failed shutdown was not reported")
                shell(guest, "test -f /run/update-power-called && "
                      "test ! -e /var/lib/revival-state/system-update/request")
                assert request(api + "?action=cancel", cookie=cookie, body={})[0] == 200
                shell(guest, "printf verified >/run/ssh-transfer.swu && "
                      "revivalctl system-update upload /run/ssh-transfer.swu >/run/update-cli.json")
                assert request(api, cookie=cookie)[1]["bytes"] == 8
                shell(guest, "revivalctl system-update cancel >/dev/null")
                bridge = "/run/revival-system-bootstrap"
                shell(guest, f"umask 077; mkdir -p {bridge}/bin && cp /bin/busybox {bridge}/bin/busybox && "
                      f"ln -s busybox {bridge}/bin/stat && cp /run/update-verifier {bridge}/usb-release-rescue && "
                      f"cp /etc/revival/usb-release-signers.pem {bridge}/release-ed25519.pub.pem && "
                      "REVIVAL_SYSTEM_UPDATE_BOOTSTRAP=1 /usr/sbin/revival-system-update "
                      "upload /run/ssh-transfer.swu >/run/update-bridge.json")
                assert request(api, cookie=cookie)[1]["bytes"] == 8
                shell(guest, "revivalctl system-update cancel >/dev/null")
                shell(guest, "umask 077; u=/var/lib/revival-state/system-update; "
                      "printf 'revival-system-update-v1\\n' >$u/held && "
                      "cat /proc/sys/kernel/random/boot_id >$u/trial && "
                      "cat $u/trial >/dev/.revival-usb-maintenance-trial")
                assert request(api, cookie=cookie)[1]["phase"] == "trial"
                shell(guest, "/etc/init.d/S99revival-system-update start")
                for _ in range(20):
                    if request(api, cookie=cookie)[1]["phase"] == "installed":
                        break
                    time.sleep(.25)
                else:
                    raise AssertionError("boot trial was not acknowledged by running HTTPS")
                shell(guest, "test ! -e /var/lib/revival-state/system-update/held && "
                      "test ! -e /dev/.revival-usb-maintenance-trial")
                print("PASS HTTPS chunks, CLI and bootstrap upload, origin and offset guards, failed-shutdown disarm and boot confirmation")
                return
            if args.app_bundle:
                bundle = args.app_bundle.read_bytes()
                assert request("/api/apps")[0] in {401, 403}
                assert request("/api/apps?action=install", body=bundle)[0] in {401, 403}
                assert request("/api/apps?action=install", cookie=cookie, body=bundle,
                               origin="https://invalid.example")[0] == 403
                assert request("/api/apps", cookie=cookie) == (200, {"schema": 1, "apps": []})
                assert request("/api/apps?action=inspect", cookie=cookie, body=b"invalid")[0] == 400
                previous = previous_payload = None
                if args.app_previous:
                    status, old = request("/api/apps?action=install", cookie=cookie, body=args.app_previous.read_bytes())
                    assert status == 200 and old["app"]["id"] == "amule" and old["app"]["installed"], (status, old)
                    previous = old["app"]["version"]
                    previous_payload = materialized_amule(guest)
                    shell(guest, f"umask 077; printf 'preserve across package versions\\n' >{AMULE_STATE}/upgrade-fixture")
                status, info = request("/api/apps?action=inspect", cookie=cookie, body=bundle)
                assert status == 200 and info["app"]["installed"] == (previous is not None), (status, info)
                assert info["app"]["current_version"] == previous, info
                status, result = request("/api/apps?action=install", cookie=cookie, body=bundle)
                assert status == 200 and result["app"]["installed"], (status, result)
                identifier = result["app"]["id"]
                version = result["app"]["version"]
                if previous:
                    assert identifier == "amule" and result["app"]["previous_version"] == previous, result
                    assert materialized_amule(guest)[1] != previous_payload[1]
                output = shell(guest, "revivalctl apps list")
                apps = json.loads(next(line for line in output.splitlines() if line.startswith("{")))
                assert any(app["id"] == identifier and app["version"] == version for app in apps["apps"])
                if identifier == "amule":
                    status, service = request("/api/amule?action=status", cookie=cookie)
                    assert status == 200 and service["installed"] and not service["running"], (status, service)
                    assert request("/api/amule?action=start", cookie=cookie, body={}) == (
                        202, {"accepted": True, "action": "start"})
                    for _ in range(20):
                        status, service = request("/api/amule?action=status", cookie=cookie)
                        if status == 200 and service.get("last_error") == "service_disabled" and not service["transition"]:
                            break
                        time.sleep(.25)
                    else:
                        raise AssertionError(("disabled start result missing", status, service))
                    assert request("/amule/api/v1/auth/session")[0] in {401, 403}
                    session = request("/amule/api/v1/auth/session", cookie=cookie)
                    assert session == (200, {"role": "admin", "cancel_partial": True}), session
                    shell(guest, "revival-apps materialize amule")
                    for uncached in ("/amule/", "/amule/api/v1/auth/session"):
                        status, response_headers, body = asset_reply(uncached, cookie)
                        assert status == 200 and body, (uncached, status)
                        assert response_headers["cache-control"] == ["no-store"], response_headers
                    _, _, page = asset_reply("/amule/", cookie)
                    assets = ["js/api.js", "css/revival.css"]
                    if b'src="js/boot.js"' in page:
                        assets.append("js/boot.js")
                    for asset in assets:
                        status, response_headers, _ = asset_reply("/amule/" + asset, cookie)
                        assert status == 302 and response_headers["cache-control"] == ["no-store"], response_headers
                        location, = response_headers["location"]
                        revision = re.fullmatch(r"/amule/assets/([0-9a-f]{64})/" + re.escape(asset), location)
                        assert revision, location
                        shell(guest, "test \"$(cat /run/revival-apps/amule/payload/.asset-revision)\" = " + revision[1])
                        status, response_headers, body = asset_reply(location, cookie)
                        assert status == 200 and body, (location, status)
                        assert response_headers["cache-control"] == ["private, max-age=31536000, immutable"], response_headers
                        assert response_headers["vary"] == ["Cookie"], response_headers
                        status, response_headers, _ = asset_reply(location)
                        assert status in {401, 403} and response_headers["cache-control"] == ["no-store"]
                        other_revision = ("0" if revision[1][0] != "0" else "1") + revision[1][1:]
                        status, response_headers, _ = asset_reply(location.replace(revision[1], other_revision, 1), cookie)
                        assert status == 404 and response_headers["cache-control"] == ["no-store"]
                    status, response_headers, _ = asset_reply(f"/amule/assets/{revision[1]}/index.html", cookie)
                    assert status == 404 and response_headers["cache-control"] == ["no-store"]
                    marker = "/run/revival-apps/amule/payload/.asset-revision"
                    shell(guest, f"mv {marker} {marker}.test")
                    status, response_headers, body = asset_reply("/amule/js/api.js", cookie)
                    assert status == 200 and body and response_headers["cache-control"] == ["no-store"]
                    shell(guest, f"mv {marker}.test {marker}")
                    print("PASS authenticated aMule versioned static cache, no-store documents, errors and API")
                    assert request("/amule/api/v1/auth/login", cookie=cookie, body={})[0] == 404
                    assert request("/amule/api/v1/downloads", cookie=cookie, body={"links": ["ed2k://|file|x"]},
                                   origin="https://invalid.example")[0] == 403
                    assert request("/amule/api/v1/downloads", cookie=cookie, body={"links": ["http://localhost/"]})[0] == 400
                    if args.amule_profile:
                        put_text(guest, "/run/thermal-fixture", '#!/bin/sh\n[ "$#:$1" = 1:ready ]\n')
                        shell(guest, "chmod 0755 /run/thermal-fixture && "
                              "mount --bind /run/thermal-fixture /usr/sbin/revival-thermal && "
                              "mdadm --create /dev/md0 --metadata=1.0 --level=1 --raid-devices=2 "
                              "--assume-clean --run /dev/sdb /dev/sdc && mkfs.ext4 -q /dev/md0 && "
                              "mount -o errors=remount-ro /dev/md0 /srv/revival/data && chmod 0777 /srv/revival/data")
                        shell(guest, 'array=$(mdadm --detail --export /dev/md0 | sed -n "s/^MD_UUID=//p") && '
                              'fs=$(blkid /dev/md0 | cut -d \'"\' -f2) && '
                              'sequence=$(cat /sys/class/block/md0/diskseq) && device=$(cat /sys/class/block/md0/dev) && '
                              'mount_id=$(awk \'$5=="/srv/revival/data" {print $1}\' /proc/self/mountinfo) && '
                              'umask 077; printf "%s %s %s %s %s\\n" "$sequence" "$device" "$array" "$fs" "$mount_id" '
                              '>/run/revival-raid-write.owner && revival-raid-read-write status && '
                              'revivalctl config set amule.enabled true && revivalctl config set amule.ed2k false && '
                              'revivalctl config set amule.kad false && revivalctl config set amule.min_free_mib 128 && '
                              'revision=$(revivalctl config get amule | sed -n \'s/.*"revision":"\\([0-9a-f]*\\)".*/\\1/p\') && '
                              'test -n "$revision" && revivalctl config apply amule "$revision"')
                        assert request("/api/amule?action=start", cookie=cookie, body={}) == (
                            202, {"accepted": True, "action": "start"})
                        assert request("/amule/api/v1/auth/session", cookie=cookie) == (200, {"role": "admin", "cancel_partial": True})
                        for _ in range(30):
                            service = request("/api/amule?action=status", cookie=cookie)
                            if service[0] == 200 and service[1].get("api_ready"):
                                break
                            time.sleep(.5)
                        else:
                            raise AssertionError(("queued start failed", service))
                        shell(guest, "umask 077; token=/run/revival-amule-gateway/cache/token; "
                              "printf '%s\\n%s' \"$(($(date +%s) + 3600))\" aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa >\"$token\" && "
                              "chown \"revival-web:$(id -g revival-web)\" \"$token\" && chmod 0600 \"$token\"")
                        with ThreadPoolExecutor(max_workers=2) as pool:
                            pending = [pool.submit(request, "/amule/api/v1/status", cookie=cookie) for _ in range(2)]
                            statuses = [probe.result() for probe in pending]
                        if any(status != 200 for status, _ in statuses):
                            shell(guest, "ls -lan /run/revival-amule-gateway /run/revival-amule-gateway/cache; "
                                  "grep 0100007F:3979 /proc/net/tcp; "
                                  "logread | grep -F 'Revival aMule local API' | tail -6; "
                                  "tail -6 /run/revival-amule/jail/logs/amuleapi.log; true")
                        assert all(status == 200 and "speeds" in data for status, data in statuses), statuses
                        shell(guest, "token=/run/revival-amule-gateway/cache/token; "
                              "test \"$(head -n 1 \"$token\")\" -gt \"$(date +%s)\" && "
                              "touch -t 202001010000 \"$token\" && stat -c %Y \"$token\" >/run/amule-token-mtime")
                        cached = request("/amule/api/v1/status", cookie=cookie)
                        assert cached[0] == 200 and "speeds" in cached[1], cached
                        shell(guest, "test \"$(stat -c %Y /run/revival-amule-gateway/cache/token)\" = "
                              "\"$(cat /run/amule-token-mtime)\"")
                        # A failed technical login must not reset the browser session
                        # or make each concurrent caller retry the failing login.
                        shell(guest, "gateway=/run/revival-amule-gateway; "
                              "mv \"$gateway/password\" \"$gateway/password.test\" && "
                              "truncate -s 0 \"$gateway/cache/token\"")
                        failed = request("/amule/api/v1/status", cookie=cookie)
                        assert failed == (503, {"error": "amule_unavailable"}), failed
                        shell(guest, "gateway=/run/revival-amule-gateway; "
                              "test \"$(cat \"$gateway/cache/token\")\" = '!' && "
                              "mv \"$gateway/password.test\" \"$gateway/password\"")
                        assert request("/amule/api/v1/auth/session", cookie=cookie) == (200, {"role": "admin", "cancel_partial": True})
                        for _ in range(12):
                            recovered = request("/amule/api/v1/status", cookie=cookie)
                            if recovered[0] == 200:
                                break
                            time.sleep(.5)
                        else:
                            raise AssertionError(("technical login did not recover", recovered))
                        digest = "8531d9b167fa7675adcc8167c0a9d690"
                        added = request("/amule/api/v1/downloads", cookie=cookie,
                                        body={"links": [f"ed2k://|file|revival-test.txt|20|{digest}|/"]})
                        assert added[0] == 202 and added[1]["results"][0]["ok"], added
                        for attempt in range(12):
                            response = request("/amule/api/v1/downloads?status=all&limit=1", cookie=cookie)
                            if response[0] == 200 and any(row["hash"] == digest for row in response[1]["downloads"]):
                                break
                            time.sleep(.25)
                        else:
                            raise AssertionError(("eD2k link missing from the queue", response))
                        shell(guest, "pidof amuled >/run/amule-test-core && kill -KILL \"$(pidof amuleapi)\"")
                        service = request("/api/amule?action=status", cookie=cookie)
                        assert service[0] == 200 and service[1]["running"], service
                        for _ in range(30):
                            service = request("/api/amule?action=status", cookie=cookie)
                            if service[0] == 200 and service[1].get("api_ready"):
                                break
                            time.sleep(.5)
                        else:
                            raise AssertionError(("aMule web API did not recover", service))
                        shell(guest, "test \"$(pidof amuled)\" = \"$(cat /run/amule-test-core)\"")
                        queue = request("/amule/api/v1/downloads?status=all&limit=1", cookie=cookie)
                        assert queue[0] == 200 and any(row["hash"] == digest for row in queue[1]["downloads"]), queue
                        assert request("/amule/api/v1/clients?limit=1", cookie=cookie)[0] == 200
                        other = "9a27bb6c65b0080f149f52aeeafb081b"
                        added = request("/amule/api/v1/downloads", cookie=cookie,
                                        body={"links": [f"ed2k://|file|revival-preserved.txt|26|{other}|/"]})
                        assert added[0] == 202 and added[1]["results"][0]["ok"], added
                        downloads = "/amule/api/v1/downloads"
                        path = f"{downloads}/{digest}"
                        other_path = f"{downloads}/{other}"
                        for _ in range(12):
                            code, remaining = request(other_path, cookie=cookie)
                            if code == 200:
                                break
                            time.sleep(.25)
                        else:
                            raise AssertionError(("second eD2k link missing from the queue", remaining))
                        code, partial = request(path, cookie=cookie)
                        assert code == 200, (code, partial)
                        target = {key: partial[key] for key in ("ecid", "name", "directory", "status")}
                        fixture_dir = "/run/revival-amule/jail"
                        selected_part, other_part = (shlex.quote(fixture_dir + row["directory"] + "/" +
                                                                 row["part_file_name"].removesuffix(".met"))
                                                     for row in (partial, remaining))
                        assert selected_part != other_part
                        shell(guest, f"test -f {selected_part} && test -f {selected_part}.met && "
                              f"test -f {other_part} && test -f {other_part}.met")
                        confirm = {"confirmed_target": target}
                        assert request(path, body=confirm, method="DELETE")[0] in {401, 403}
                        assert request(path, cookie=cookie, body=confirm,
                                       origin="https://invalid.example", method="DELETE")[0] == 403
                        assert request(downloads, cookie=cookie, body=confirm, method="DELETE")[0] == 404
                        assert request(path, cookie=cookie, body={}, method="DELETE")[0] == 400
                        assert request(path, cookie=cookie, body={"confirmed_target": {**target, "status": "completed"}},
                                       method="DELETE")[0] == 400
                        assert request(path, cookie=cookie, body={"confirmed_target": {**target, "name": "stale.txt"}},
                                       method="DELETE")[0] == 409
                        assert request(path, cookie=cookie)[0] == 200
                        assert request(path, cookie=cookie, body=confirm, method="DELETE") == (204, {})
                        for _ in range(12):
                            if request(path, cookie=cookie)[0] == 404:
                                break
                            time.sleep(.25)
                        else:
                            raise AssertionError("cancelled eD2k link is still in the queue")
                        assert request(other_path, cookie=cookie)[0] == 200
                        shell(guest, f"test ! -e {selected_part} && test ! -e {selected_part}.met && "
                              f"test -f {other_part} && test -f {other_part}.met")
                        assert request("/api/apps?action=uninstall", cookie=cookie, body={"id": identifier})[0] == 409
                        assert request("/api/amule?action=stop", cookie=cookie, body={}) == (
                            202, {"accepted": True, "action": "stop"})
                        for _ in range(30):
                            service = request("/api/amule?action=status", cookie=cookie)
                            if service[0] == 200 and not service[1]["running"] and not service[1]["transition"]:
                                break
                            time.sleep(.5)
                        else:
                            raise AssertionError(("queued stop failed", service))
                        shell(guest, "test ! -e /run/revival-amule-gateway")
                        print("PASS aMule HTTPS queued start/stop, concurrent token renewal, eD2k queue and API recovery")
                    print("PASS optional aMule package, RAID start gate, authenticated assets and restricted loopback gateway")
                assert request("/api/apps?action=install", cookie=cookie, body=bundle)[0] == 409
                if previous:
                    status, rolled = request("/api/apps?action=rollback", cookie=cookie, body={"id": identifier})
                    assert status == 200 and rolled["app"]["version"] == previous, (status, rolled)
                    assert rolled["app"]["previous_version"] == version, rolled
                    assert materialized_amule(guest) == previous_payload
                    shell(guest, f"grep -Fxq 'preserve across package versions' {AMULE_STATE}/upgrade-fixture")
                    print("PASS signed aMule upgrade and rollback, restored executable, asset revision and persistent app data")
                status, result = request("/api/apps?action=uninstall", cookie=cookie, body={"id": identifier})
                assert status == 200 and not result["app"]["installed"], (status, result)
                print("PASS HTTPS owner session and origin, signed package inspect/install, CLI parity, duplicate and uninstall")
                return
            assert request("/api/listener", cookie=cookie) == (200, {"port": 8443, "bind": "auto", "trial": None})
            release_fallback()
            shell(guest, "/etc/init.d/S55revival-observer stop && /etc/init.d/S55revival-observer start")
            await_port(8443, "native")
            await_port(9443)
            assert request("/api/admin", owner=True, port=9443) == (200, {"result": "ok"})
            cookie = login(name, password)
            assert request("/api/listener", cookie=cookie) == (200, {"port": 8443, "bind": "auto", "trial": None})
            status, cert = request("/api/tls", cookie=cookie)
            assert status == 200 and cert["mode"] == "device" and cert["certificate"]["status"] == "valid", (status, cert)
            shell(guest, f"sha256sum {OBS}/native/server.key {OBS}/native/device-ca.crt >/run/native-identity.sha256")
            status, renewed = request("/api/tls?action=renew", cookie=cookie, body={})
            assert status == 200 and renewed["certificate"]["sha256"] != cert["certificate"]["sha256"], (status, renewed)
            shell(guest, f"wanted=$(sha256sum {OBS}/native/server.crt | cut -d ' ' -f 1) && "
                  f"for step in $(seq 22); do grep -Fxq \"$wanted\" {MANAGED}/tls-active 2>/dev/null && break; sleep 1; done; "
                  f"grep -Fxq \"$wanted\" {MANAGED}/tls-active && sha256sum -c /run/native-identity.sha256")
            cookie = login(name, password)
            assert request("/api/admin", owner=True, port=9443) == (200, {"result": "ok"})
            assert request("/api/listener?action=trial", cookie=cookie,
                           body={"port": 9443, "bind": "auto"}) == (400, {"error": "mtls_port_reserved"})
            assert request("/api/listener?action=trial", cookie=cookie,
                           body={"port": 2222, "bind": "auto"}) == (400, {"error": "invalid_listener"})
            occupy_fallback(9543)
            assert request("/api/listener?action=trial", cookie=cookie,
                           body={"port": 9543, "bind": "eth0"}) == (409, {"error": "port_in_use"})
            release_fallback()
            status, trial = request("/api/listener?action=trial", cookie=cookie,
                                    body={"port": 9543, "bind": "eth0"})
            assert status == 200 and trial["trial"], (status, trial)
            await_port(9543, "native")
            cookie = login(name, password, port=9543)
            confirmed = request("/api/listener?action=confirm", port=9543, cookie=cookie,
                                body={"token": trial["trial"]["token"]})
            assert confirmed == (200, {"port": 9543, "bind": "eth0", "trial": None}), confirmed
            assert request("/api/admin", owner=True, port=9443) == (200, {"result": "ok"})
            if args.native_ipv4:
                status, before = request("/api/network", port=9543, cookie=cookie)
                assert status == 200 and before["can_trial"] and before["web_port"] == 9543, before
                config_candidate = {"interface": "eth0", "address": CANDIDATE, "prefix": 24,
                                    "gateway": "", "dns": ""}
                status, result = request("/api/network?action=trial", port=9543, cookie=cookie, body=config_candidate)
                assert status == 200 and result["trial"]["url"] == f"https://{CANDIDATE}:9543/", (status, result)
                assert request("/api/session", port=9543, candidate=True) == (200, {"authenticated": False})
                assert request("/api/admin", port=9443, owner=True) == (200, {"result": "ok"})
                token = {"token": result["trial"]["token"]}
                status, canceled = request("/api/network?action=cancel", port=9543, cookie=cookie, body=token)
                assert status == 200 and canceled["trial"] is None and canceled["saved"] is None, (status, canceled)
                assert request("/api/session", port=9543, candidate=True)[0] == 0
                print("PASS migrated native CA on the candidate IPv4 and non-default HTTPS port, with mTLS available")

            shell(guest, "revival-web-listener mtls 0 | grep -Fxq '{\"mtls_port\":0}' && "
                  "/etc/init.d/S55revival-observer stop && /etc/init.d/S55revival-observer start")
            await_port(9543, "native")
            assert request("/api/admin", owner=True, port=9443)[0] == 0
            assert request("/api/admin", cookie=login(name, password, port=9543),
                           port=9543) == (200, {"result": "ok"})
            print("PASS mTLS off by default, explicit opt-in and reversible opt-out with native HTTPS preserved")
            shell(guest, f"sha256sum -c /run/legacy.sha256 && grep -qx '9543 eth0' {OBS}/native/auto-port && "
                  "test -z \"$(find /run -maxdepth 1 -name 'revival-passdb-probe.*')\" && "
                  "test \"$(pidof smbd)\" = \"$(cat /run/legacy-smb.pid)\" && "
                  f"smbclient //{LAN}/data -A /run/smb-owner.auth -m SMB3 --client-protection=encrypt -c ls | grep legacy-sample")
            if args.collision:
                shell(guest, f"smbclient //{LAN}/data -A /run/smb-admin.auth -m SMB3 --client-protection=encrypt -c ls | grep legacy-sample")
            shell(guest, "kill -TERM $(pidof smbd) && /etc/init.d/S55revival-observer stop")
            print("PASS conflicting HTTPS ports refused with legacy state intact, native login survived a late fallback bind conflict")
            print("PASS RC7-format state, preserved TLS/passdb, autonomous native login, port trial and mTLS fallback")
            print("PASS legacy SMB credentials retained" + (" and colliding admin retained with alternate native user" if args.collision else ""))
        finally:
            guest.close(force=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("qemu", "kernel", "dtb", "dtc", "disk", "log"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--collision", action="store_true")
    parser.add_argument("--native-ipv4", action="store_true")
    parser.add_argument("--app-bundle", type=Path, help="exercise the app workflow after native HTTPS provisioning")
    parser.add_argument("--app-previous", type=Path, help="signed aMule package to install before --app-bundle")
    parser.add_argument("--amule-profile", action="store_true", help="run the installed app on disposable RAID members")
    parser.add_argument("--system-update", action="store_true", help="exercise the system update transport")
    args = parser.parse_args()
    if args.app_previous and not args.app_bundle:
        parser.error("--app-previous requires --app-bundle")
    before = BASIC["digest"](args.disk)
    with TemporaryDirectory(prefix="revival-web-migration-") as path:
        verify(args, Path(path))
    assert BASIC["digest"](args.disk) == before
