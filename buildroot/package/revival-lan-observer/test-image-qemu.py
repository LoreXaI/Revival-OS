#!/usr/bin/env python3
"""Qualify the installed launcher and state gate on a disposable QEMU snapshot."""

import argparse
from datetime import datetime, timezone
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
import tempfile

import pexpect

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
FIXTURE = runpy.run_path(str(REPO / "buildroot/phase5/test-services-qemu.py"))
issue_certificates = runpy.run_path(str(HERE / "test-observer.py"))["issue_certificates"]
shell, put_text, free_port = (FIXTURE[key] for key in ("shell", "put_text", "port_on_loopback"))
LAN = "10.0.2.15"
START = f"/usr/sbin/revival-observer {LAN}"
STATE = "/var/lib/revival-state/observer"
VOLATILE = "/run/revival-observer"
SERVICE = "/etc/init.d/S55revival-observer"
FILES = ("server.crt", "server.key", "client-ca.crt")


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").digest()


def upload(guest, credentials, destination):
    log = guest.logfile_read
    guest.logfile_read = None
    try:
        for name in FILES:
            put_text(guest, f"{destination}/{name}", (credentials / name).read_text())
    finally:
        guest.logfile_read = log


def launch(guest, *, state=False):
    suffix = " --state" if state else ""
    shell(guest, f"{START}{suffix} > /run/observer.log 2>&1 & echo $! > /run/observer.pid")
    bound = "awk '$2==\"0F02000A:20FB\" && $4==\"0A\" {found=1} END {exit !found}' /proc/net/tcp"
    wildcard = "awk '$2==\"00000000:20FB\" && $4==\"0A\" {found=1} END {exit !found}' /proc/net/tcp"
    try:
        shell(guest, f"for trial in 1 2 3 4 5; do {bound} && break; sleep 1; done; "
              "pid=$(pidof lighttpd) && test -n \"$pid\" && "
              "awk -v uid=$(id -u revival-observer) -v gid=$(id -g revival-observer) "
              "'/^Uid:/ { u=($2==uid && $3==uid && uid>0) } "
              "/^Gid:/ { g=($2==gid && $3==gid && gid>0) } END { exit !(u && g) }' /proc/$pid/status && "
              f"{bound} && ! {wildcard}")
    except RuntimeError as error:
        print(shell(guest, "cat /run/observer.log /proc/net/tcp; ps"))
        raise error


def stop(guest):
    shell(guest, "kill -TERM $(cat /run/observer.pid) && "
          "( wait $(cat /run/observer.pid) || : ); "
          "for trial in 1 2 3 4 5; do pidof lighttpd >/dev/null || break; sleep 1; done; "
          "! pidof lighttpd && ! pidof admin-broker && test ! -e /run/revival-observer-admin && "
          "set -- /run/revival-observer.* && test ! -e \"$1\"")


def test(root, args):
    candidate_ip = "10.0.2.16"
    privileged = args.admin or args.config or args.management or args.storage_automation or args.operational_admin
    issue_certificates(root, administrator_test=privileged,
                       extra_server_ip=candidate_ip if args.network_trial else None)
    prior = digest(args.disk)
    port = free_port()
    candidate_port = free_port() if args.network_trial else None
    netdev = f"user,id=lab,restrict=on,hostfwd=tcp:127.0.0.1:{port}-:8443"
    if candidate_port:
        netdev += f",hostfwd=tcp:127.0.0.1:{candidate_port}-{candidate_ip}:8443"
    dtb = root / "seeded.dtb"
    tree = subprocess.check_output([args.dtc, "-q", "-I", "dtb", "-O", "dts", args.dtb], text=True)
    if tree.count("\tchosen {") != 1 or "rng-seed" in tree:
        raise ValueError("unexpected fixture DTB")
    tree = tree.replace("\tchosen {", f"\tchosen {{\n\t\trng-seed = [{os.urandom(64).hex(' ')}];")
    subprocess.run([args.dtc, "-q", "-I", "dts", "-O", "dtb", "-o", dtb, "-"],
                   input=tree, text=True, check=True)
    command = [
        "-M", "versatilepb", "-cpu", "arm926", "-m", "256", "-nographic", "-no-reboot",
        "-audio", "none", "-monitor", "none", "-snapshot",
        "-kernel", str(args.kernel), "-dtb", str(dtb),
        "-drive", f"file={args.disk},if=scsi,format=raw",
        "-append", "console=ttyAMA0,115200 root=/dev/sda1 rootwait ro rootflags=noload init=/bin/sh panic=-1",
        "-netdev", netdev,
        "-device", "rtl8139,netdev=lab,romfile=",
    ]
    if args.admin or args.storage_automation:
        for name in ("member-a", "member-b"):
            member = root / name
            with member.open("xb") as stream:
                stream.truncate(32 * 1024**2)
            command += ["-drive", f"file={member},if=scsi,format=raw"]

    def request(path, *, authenticated=True):
        curl = ["curl", "--noproxy", "*", "-sS", "--max-time", "5", "--cacert", str(root / "ca.crt")]
        if authenticated:
            curl += ["--cert", str(root / "client.crt"), "--key", str(root / "client.key")]
        return subprocess.run([*curl, f"https://127.0.0.1:{port}{path}"],
                              capture_output=True, text=True, timeout=7)

    def api(path, *, certificate="client", body=None, origin=True, connection_port=None):
        site = f"https://127.0.0.1:{connection_port or port}"
        curl = ["curl", "--noproxy", "*", "-sS", "--max-time", "18", "--cacert", str(root / "ca.crt"),
                "--cert", str(root / f"{certificate}.crt"), "--key", str(root / f"{certificate}.key"),
                "-w", "\n%{http_code}"]
        if body is not None:
            curl += ["-H", "Content-Type: application/json", "-H", "X-Revival-Admin: 1",
                     "-H", "Origin: " + (site if origin else "https://example.invalid"),
                     "--data-raw", json.dumps(body)]
        response = subprocess.run([*curl, site + path],
                                  capture_output=True, text=True, check=True, timeout=20)
        body, _, status = response.stdout.rpartition("\n")
        return int(status), json.loads(body)

    def administrative(path="", *, certificate="client", operation=None, origin=True):
        status, response = api("/api/admin" + path, certificate=certificate, body=operation, origin=origin)
        return status, response["result"]

    def configuration(guest):
        endpoint = "/api/config"
        system = endpoint + "?domain=system"
        assert api(endpoint, certificate="observer")[0] == 403
        status, catalog = api(endpoint)
        assert status == 200 and any(item["domain"] == "system" for item in catalog["domains"])
        assert api(endpoint + "?domain=unknown")[0] == 404
        status, settings = api(system)
        assert status == 200 and settings["domain"] == "system"
        before = settings["values"]
        candidate = {**before, "hostname": "revival-web-fixture"}
        body = {"revision": settings["revision"], "values": candidate}
        assert api(system + "&action=save", certificate="observer", body=body)[0] == 403
        assert api(system + "&action=save", body=body, origin=False)[0] == 403
        assert api(system + "&action=validate", body=body)[0] == 200
        status, saved = api(system + "&action=save", body=body)
        assert status == 200 and saved["dirty"] and saved["effective"] == before
        assert api(system + "&action=save", body=body)[0] == 409
        cli = shell(guest, "revivalctl config get system")
        assert json.loads(next(line for line in cli.splitlines() if line.startswith("{"))) == saved
        status, applied = api(system + "&action=apply", body={"revision": saved["revision"]})
        assert status == 200 and not applied["dirty"] and applied["effective"] == candidate
        shell(guest, "test \"$(hostname)\" = revival-web-fixture")
        status, rolled_back = api(system + "&action=rollback", body={"revision": applied["revision"]})
        assert status == 200 and rolled_back["effective"] == before
        for domain in ("samba", "nfs", "rtorrent", "thermal", "energy"):
            url = f"{endpoint}?domain={domain}"
            status, settings = api(url)
            assert status == 200 and settings["domain"] == domain, settings
            assert api(url + "&action=validate", body={
                "revision": settings["revision"], "values": settings["values"],
            })[0] == 200, domain
        print("PASS installed settings API owner identity, origin, revision, shared CLI state, apply and rollback")

    def management(guest):
        for endpoint, mutation in (("/api/network", "trial"), ("/api/access", "create")):
            assert api(endpoint, certificate="observer")[0] == 403, endpoint
            assert api(endpoint + "?action=" + mutation, body={}, origin=False)[0] == 403, endpoint
            assert api(endpoint + "?action=" + mutation, certificate="observer", body={})[0] == 403
            assert api(endpoint + "?action=unsupported", body={})[0] == 400
        shell(guest, f"printf 'eth0 {LAN} dhcp\n' >/run/interface")
        status, network = api("/api/network")
        assert status == 200 and network["current"]["address"] == LAN, (status, network)
        assert network["trial"] is None
        assert api("/api/network?action=trial", body={"address": "127.0.0.1"})[0] == 400
        status, access = api("/api/access")
        assert status == 200 and not access["users"] and isinstance(access["revision"], str), (status, access)
        assert api("/api/access?action=create", body={"name": "root"})[0] == 400
        assert api("/api/logs", certificate="observer")[0] == 403
        status, logs = api("/api/logs")
        assert status == 200 and logs["text"] == "observer-log-proof\n" and not logs["truncated"], (status, logs)
        clear_logs = "/api/logs?action=clear-view"
        cursor = {"cursor": logs["cursor"]}
        assert api(clear_logs, certificate="observer", body=cursor)[0] == 403
        assert api(clear_logs, body=cursor, origin=False)[0] == 403
        assert api(clear_logs)[0] == 400
        shell(guest, "printf 'observer-log-concurrent\\n' >>/run/revival-log/messages")
        assert api(clear_logs, body=cursor) == (200, {"schema": 1, "cleared": True})
        status, logs = api("/api/logs")
        assert status == 200 and "observer-log-concurrent\n" in logs["text"] and "observer-log-proof" not in logs["text"]
        shell(guest, "grep -qx observer-log-proof /run/revival-log/messages")

        shell(guest, "mkdir -p -m 0755 /run/revival-storage-events && "
              "/usr/libexec/revival/storage-event warning test-history 'Storage history fixture'")
        sample = json.loads(request("/api/telemetry").stdout)["storage_events"]
        assert sample["events"][-1]["code"] == "test-history"
        clear_events = "/api/storage-events?action=clear-history"
        revision = {"revision": sample["revision"]}
        assert api(clear_events, certificate="observer", body=revision)[0] == 403
        assert api(clear_events, body=revision, origin=False)[0] == 403
        assert api(clear_events)[0] == 400
        assert api(clear_events, body=revision) == (200, {"schema": 1, "cleared": True})
        assert not json.loads(request("/api/telemetry").stdout)["storage_events"]["events"]
        shell(guest, "test ! -s /var/lib/revival-state/storage-events/history.tsv && "
              "grep -q test-history /run/revival-storage-events/lcd-alert")
        print("PASS mTLS management routes, origin checks, ARM network/access and scoped history clearing")

    def network_trial(guest):
        endpoint = "/api/network"
        candidate = {"interface": "eth0", "address": candidate_ip, "prefix": 24,
                     "gateway": "", "dns": ""}
        status, started = api(endpoint + "?action=trial", body=candidate)
        if status != 200:
            print(shell(guest, f"cat /sys/class/net/eth0/carrier; ip -4 address show; "
                              f"sh -x /usr/libexec/revival/network-native trial eth0 {candidate_ip} 24; "
                              "/usr/libexec/revival/network-native cancel || :"))
        assert status == 200 and started["trial"]["address"] == candidate_ip, (status, started)
        token = {"token": started["trial"]["token"]}
        assert api(endpoint + "?action=confirm", body=token)[0] == 409
        status, view = api(endpoint, connection_port=candidate_port)
        assert status == 200 and view["trial"]["token"] == token["token"], (status, view)
        status, cancelled = api(endpoint + "?action=cancel", body=token)
        assert status == 200 and cancelled["trial"] is None and cancelled["saved"] is None
        shell(guest, f"! ip -4 addr show eth0 | grep -q {candidate_ip} && "
                     "test ! -e /var/lib/revival-state/network-static")
        status, started = api(endpoint + "?action=trial", body=candidate)
        assert status == 200, (status, started)
        status, confirmed = api(endpoint + "?action=confirm", connection_port=candidate_port,
                                body={"token": started["trial"]["token"]})
        assert status == 200 and confirmed["saved"] == candidate and confirmed["restart_required"], confirmed
        token_saved = started["trial"]["token"]
        assert re.fullmatch("[0-9a-f]{32}", token_saved), token_saved
        shell(guest, f"grep -Fx 'eth0 {candidate_ip} 24 - - {token_saved}' "
                     "/var/lib/revival-state/network-static && "
                     "/usr/libexec/revival/network-native cancel")
        print("PASS ARM live secondary HTTPS, wrong-listener refusal, manual rollback and confirmation")

    def operational_admin(guest):
        endpoints = {"/api/power": "reboot", "/api/remote": "trial", "/api/storage-layout": "commit"}
        for endpoint, operation in endpoints.items():
            mutation = endpoint + "?action=" + operation
            assert api(endpoint, certificate="observer")[0] == 403
            assert api(mutation, body={}, origin=False)[0] == 403
            assert api(mutation, certificate="observer", body={})[0] == 403
            assert api(mutation)[0] == 400
            assert api(mutation, body={})[0] == 400
        status, power = api("/api/power")
        assert status == 200 and power["phase"] == "idle" and power["capabilities"]["reboot"]
        assert not power["capabilities"]["poweroff"] and re.fullmatch("[0-9a-f-]{36}", power["boot"])
        status, remote = api("/api/remote")
        assert status == 200 and remote["ssh"]["enabled"] and remote["ssh"]["port"] == 2222, remote
        assert not remote["telnet"]["enabled"] and remote["trial"] is None
        status, layout = api("/api/storage-layout")
        assert (status, layout["schema"], layout["job"]) == (200, 1, None), layout
        data = shell(guest, "revivalctl storage-layout status")
        assert json.loads(next(line for line in data.splitlines() if line.startswith("{"))) == layout
        print("PASS ARM mTLS power, remote and disk inventory, shared CLI, method, origin and administrator guards")

    def storage_automation(guest):
        endpoint = "/api/config?domain=maintenance"
        status, values = api(endpoint)
        assert status == 200 and values["values"]["smart_minutes"] == 30, (status, values)
        settings = values["values"] | {"raid_monitor_seconds": 10}
        body = {"revision": values["revision"], "values": settings}
        status, saved = api(endpoint + "&action=save", body=body)
        assert status == 200 and saved["dirty"], (status, saved)
        status, applied = api(endpoint + "&action=apply", body={"revision": saved["revision"]})
        assert status == 200 and applied["effective"] == settings, (status, applied)
        shell(guest, "/etc/init.d/S43revival-storage-health start && "
                     "/etc/init.d/S44revival-storage-events start && "
                     "/etc/init.d/S46revival-storage-maintenance start && "
                     "grep -Fq 'revival-storage-maintenance tick' /etc/cron/crontabs/root && "
                     "grep -Fq 'revival-storage-events sample' /etc/cron/crontabs/root && "
                     "test ! -e /var/lib/revival-state/storage-maintenance-journal")
        data = json.loads(request("/api/telemetry").stdout)
        assert data["storage_maintenance"]["status"] == "disabled", data
        assert data["storage_events"]["events"] == [], data
        assert "smart_trends" in data, data
        cli = shell(guest, "revivalctl storage maintenance")
        assert json.loads(next(line for line in cli.splitlines() if line.startswith("{"))) == data["storage_maintenance"]
        scheduled = settings | {"smart_short_enabled": True, "smart_long_enabled": True}
        status, queued = api(endpoint + "&action=save", body={
            "revision": applied["revision"], "values": scheduled,
        })
        assert status == 200, (status, queued)
        status, enabled = api(endpoint + "&action=apply", body={"revision": queued["revision"]})
        assert status == 200, (status, enabled)
        shell(guest, "/usr/sbin/revival-storage-maintenance tick")
        data = json.loads(request("/api/telemetry").stdout)["storage_maintenance"]
        assert data["status"] in ("idle", "deferred") and data["next"] > 0, data
        assert data["next_job"] in ("smart-short", "smart-long"), data
        assert api(endpoint + "&action=rollback", body={"revision": enabled["revision"]})[0] == 200
        shell(guest, "test -b /dev/sdb && test -b /dev/sdc && "
                     "mdadm --create /dev/md0 --metadata=1.0 --level=1 --raid-devices=2 "
                     "--assume-clean --run /dev/sdb /dev/sdc && mkfs.ext4 -q /dev/md0 && "
                     "mount -t ext4 /dev/md0 /srv/revival/data && "
                     'printf "%s %s fixture-md fixture-ext4 %s\n" '
                     '"$(cat /sys/class/block/md0/diskseq)" "$(cat /sys/class/block/md0/dev)" '
                     "\"$(awk '$5==\"/srv/revival/data\"{print $1}' /proc/self/mountinfo)\" "
                     ">/run/revival-raid-write.owner && "
                     "/usr/sbin/revival-storage-events sample && "
                     "test -s /run/revival-storage-events/monitor-owner")
        shell(guest, "mdadm /dev/md0 --fail /dev/sdb && "
                     "for i in $(seq 1 18); do "
                     "grep -Eq 'raid-failed|raid-degraded' /run/revival-storage-events/status.json && break; sleep 1; done; "
                     "grep -Eq 'raid-failed|raid-degraded' /run/revival-storage-events/status.json")
        events = json.loads(request("/api/telemetry").stdout)["storage_events"]["events"]
        assert any(entry["code"] in ("raid-failed", "raid-degraded") for entry in events), events
        shell(guest, "/etc/init.d/S46revival-storage-maintenance stop && "
                     "/etc/init.d/S44revival-storage-events stop && "
                     "test ! -e /run/revival-storage-events/monitor-owner && "
                     "umount /srv/revival/data && mdadm --stop /dev/md0 && "
                     "rm -f /run/revival-raid-write.owner")
        print("PASS ARM maintenance settings, init hooks, native mdadm event and telemetry on disposable RAID")

    with args.log.open("w") as log:
        guest = pexpect.spawn(str(args.qemu), command, encoding="utf-8", codec_errors="replace", timeout=45)
        guest.logfile_read = log
        try:
            guest.expect(r"# $")
            now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
            shell(guest, "mount -t proc proc /proc && mount -t sysfs sysfs /sys && mount -t tmpfs tmpfs /run && "
                  f"date -u -s '{now}' && "
                  f"ip link set lo up && ip link set eth0 up && ip addr add {LAN}/24 dev eth0 && "
                  "test ! -e /etc/init.d/S50lighttpd && ! pidof lighttpd")
            shell(guest, "! /usr/sbin/revival-observer 0.0.0.0 && ! " + START + " --state && ! pidof lighttpd")
            shell(guest, f"umask 077 && /usr/sbin/revival-state start && mkdir {STATE}")
            upload(guest, root, STATE)
            shell(guest, f"chmod 0600 {STATE}/* && ln -s server.key {STATE}/fake.key && "
                  f"mv {STATE}/server.key {STATE}/source.key && mv {STATE}/fake.key {STATE}/server.key && "
                  f"! {START} --state && ! pidof lighttpd && rm {STATE}/server.key && "
                  f"mv {STATE}/source.key {STATE}/server.key && chmod 0644 {STATE}/server.key && "
                  f"! {START} --state && ! pidof lighttpd && chmod 0600 {STATE}/server.key")
            launch(guest, state=True)
            data = request("/api/telemetry")
            assert data.returncode == 0, data.stderr
            observation = json.loads(data.stdout)
            assert observation["mode"] == "read-only" and observation["runtime"] == "native"
            assert any(mount["name"] == "/" and mount["readonly"] and mount["journal_replay_disabled"]
                       for mount in observation["mounts"])
            if args.storage_health:
                assert observation["storage_health"] is None
                page = request("/")
                assert page.returncode == 0 and 'id="storage-health"' in page.stdout
                cache = "/run/revival-storage-health"
                sample = {"schema": 1, "uptime_seconds": 5,
                          "raid": {"state": "degraded", "degraded": 1, "sync_action": "idle"}, "disks": []}
                shell(guest, f"mkdir -m 0755 {cache}")
                put_text(guest, cache + "/status.json", json.dumps(sample, separators=(",", ":")) + "\n")
                shell(guest, f"chmod 0644 {cache}/status.json")
                assert json.loads(request("/api/telemetry").stdout)["storage_health"] == sample
                shell(guest, f"chmod 0666 {cache}/status.json")
                assert json.loads(request("/api/telemetry").stdout)["storage_health"] is None
                shell(guest, f"mv {cache}/status.json {cache}/sample; ln -s sample {cache}/status.json")
                assert json.loads(request("/api/telemetry").stdout)["storage_health"] is None
                print("PASS authenticated storage cache, missing cache, writable cache and symlink rejection")
            assert request("/", authenticated=False).returncode != 0
            if privileged:
                assert administrative() == (403, "denied")
            stop(guest)
            print("PASS state gate, symlink/mode refusal, mTLS, service UID/GID, LAN-only bind and /run cleanup")
            if privileged:
                der = subprocess.check_output(["openssl", "x509", "-in", root / "client.crt", "-outform", "DER"])
                put_text(guest, STATE + "/admin-client.sha256", sha256(der).hexdigest() + "\n")
                shell(guest, f"chmod 0600 {STATE}/admin-client.sha256; mkdir -p /run/revival-log; "
                      "printf 'observer-log-proof\\n' >/run/revival-log/messages")
                launch(guest, state=True)
                if args.config:
                    configuration(guest)
                if args.management:
                    management(guest)
                if args.network_trial:
                    network_trial(guest)
                if args.operational_admin:
                    operational_admin(guest)
                if args.storage_automation:
                    storage_automation(guest)
                if not args.admin:
                    stop(guest)
            if args.admin:
                assert administrative() == (200, "ok")
                assert administrative(certificate="observer") == (403, "denied")
                assert administrative(certificate="observer", operation="logs.snapshot") == (403, "denied")
                assert administrative(operation="logs.snapshot", origin=False) == (400, "invalid")
                assert administrative(operation="shell") == (400, "invalid")
                assert administrative("?service=other") == (400, "invalid")
                assert administrative("?service=smb") == (200, "not-ready")
                assert administrative("?service=rtorrent") == (200, "not-ready")
                assert administrative(operation="smb.start") == (409, "failed")
                assert administrative(operation="rtorrent.start") == (409, "failed")
                assert administrative(operation="smb.stop") == (200, "ok")
                assert administrative(operation="rtorrent.stop") == (200, "ok")
                assert administrative(operation="logs.snapshot") == (200, "ok")
                shell(guest, "grep -qx observer-log-proof /var/lib/revival-state/log/latest && "
                      "! pidof smbd rtorrent && test -S /run/revival-observer-admin/admin.sock")
                shell(guest, "test -b /dev/sdb && test -b /dev/sdc && "
                      "mdadm --create /dev/md0 --metadata=1.0 --level=1 --raid-devices=2 "
                      "--assume-clean --run /dev/sdb /dev/sdc && mkfs.ext4 -q /dev/md0 && "
                      "mdadm --readonly /dev/md0 && mount -t ext4 -o ro,noload /dev/md0 /srv/revival/data && "
                      f"(umask 077; printf '%s\\n' {LAN} >/var/lib/revival-state/nfs-client) && "
                      f"printf 'eth0 {LAN} dhcp\\n' >/run/interface")
                assert administrative(operation="nfs.start") == (200, "ok")
                assert administrative("?service=nfs") == (200, "ok")
                assert administrative(operation="nfs.stop") == (200, "ok")
                assert administrative("?service=nfs") == (200, "not-ready")
                shell(guest, "! pidof rpcbind rpc.mountd && umount /srv/revival/data && mdadm --stop /dev/md0")
                stop(guest)
                print("PASS pinned admin, observer denial, cross-origin and invalid requests, actual service and log operations")
            shell(guest, "umount /var/lib/revival-state && ! " + START + " --state && "
                  "/usr/sbin/revival-state start")
            launch(guest, state=True)
            page = request("/")
            assert page.returncode == 0 and "Telemetria Linux" in page.stdout
            stop(guest)
            if args.autostart:
                shell(guest, f"{SERVICE} start && ! {SERVICE} status && ! pidof lighttpd && "
                      f"printf '%s\n' '{LAN}' >{STATE}/autostart && chmod 0644 {STATE}/autostart && "
                      f"{SERVICE} start && ! {SERVICE} status && ! pidof lighttpd && "
                      f"chmod 0600 {STATE}/autostart && date -u -s '1970-01-02 00:00:00' && "
                      "test \"$(date -u +%Y)\" = 1970 && "
                      f"ip addr del {LAN}/24 dev eth0 && {SERVICE} start")
                shell(guest, f"{SERVICE} status >/dev/null && ! pidof lighttpd && ip addr add {LAN}/24 dev eth0 && "
                      f"sleep 2 && ! pidof lighttpd && date -u -s '{now}' && "
                      f"for trial in 1 2 3 4 5; do {SERVICE} status | grep -qx running && break; sleep 1; done; "
                      f"{SERVICE} status | grep -qx running")
                data = request("/api/telemetry")
                assert data.returncode == 0 and json.loads(data.stdout)["mode"] == "read-only"
                shell(guest, f"{SERVICE} stop && ! {SERVICE} status && ! pidof lighttpd && "
                      "set -- /run/revival-observer.* && test ! -e \"$1\" && "
                      f"rm -- {STATE}/autostart")
                print("PASS autostart is off by default, rejects invalid policy and waits for IPv4 and a non-epoch clock")
            shell(guest, f"umask 077 && mkdir {VOLATILE} && chgrp revival-observer {VOLATILE} && chmod 0750 {VOLATILE}")
            upload(guest, root, VOLATILE)
            shell(guest, f"chgrp revival-observer {VOLATILE}/* && chmod 0640 {VOLATILE}/* && "
                  "umount /var/lib/revival-state")
            launch(guest)
            assert request("/api/telemetry").returncode == 0
            stop(guest)
            print("PASS same TLS identity after state remount and independent explicit /run workflow")
        finally:
            guest.close(force=True)
    if digest(args.disk) != prior:
        raise ValueError("source disk changed despite QEMU snapshot")
    print("PASS source disk digest unchanged")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("qemu", "kernel", "dtb", "dtc", "disk", "log"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--autostart", action="store_true")
    parser.add_argument("--admin", action="store_true")
    parser.add_argument("--config", action="store_true", help="exercise installed settings API and shared CLI")
    parser.add_argument("--management", action="store_true", help="exercise installed network/access APIs")
    parser.add_argument("--network-trial", action="store_true", help="exercise secondary IPv4 through both HTTPS listeners")
    parser.add_argument("--operational-admin", action="store_true",
                        help="exercise the installed power, disk and remote administration APIs")
    parser.add_argument("--storage-health", action="store_true")
    parser.add_argument("--storage-automation", action="store_true",
                        help="verify the installed maintenance and event hooks on a disposable RAID")
    args = parser.parse_args()
    args.management |= args.network_trial
    os.umask(0o077)
    with tempfile.TemporaryDirectory(prefix="observer-image-") as scratch:
        test(Path(scratch), args)


if __name__ == "__main__":
    main()
