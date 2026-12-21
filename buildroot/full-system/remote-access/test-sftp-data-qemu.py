#!/usr/bin/env python3
"""Exercise the managed SFTP policy with a real ARM926 server and disposable RAID1."""

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
from hashlib import sha256
from http.cookies import SimpleCookie
import json
import os
from pathlib import Path
import re
import runpy
import shlex
import subprocess
from tempfile import TemporaryDirectory

import pexpect

HERE = Path(__file__).resolve().parent
RAID = runpy.run_path(str(HERE.parent / "test-raid-startup-qemu.py"))
PHASE5 = runpy.run_path(str(HERE.parents[1] / "phase5/test-services-qemu.py"))
shell = PHASE5["shell"]
SFTP = "/usr/sbin/revival-sftp-data"
LAN = "10.0.2.15"
STATE = "/var/lib/revival-state"
FILESYSTEM_UUID = "bc345678-1234-1234-1234-123456789012"
# This login exists only in the disposable virtual machine.
PASSWORD = "Revival-Fixture-Only-2491"


def check(guest, work, port, alternate, https_port, private_md=False):
    def config(command, value=None, expected=0):
        payload = ""
        if value is not None:
            payload = "printf '%s' " + shlex.quote(json.dumps(value)) + " | "
        result = shell(guest, f'{payload}{command} >/run/check.json; result=$?; '
                       f'cat /run/check.json; test "$result" = {expected}')
        return next(json.loads(line) for line in result.splitlines() if line.startswith("{"))

    def accounts(action, **value):
        if value:
            value["revision"] = config("revival-accounts get")["revision"]
        return config(f"revival-accounts {action}", value or None)

    @contextmanager
    def session(user, action=None, *, kind="sftp", endpoint_port=None):
        chosen = endpoint_port or port
        call = ["-F", "/dev/null", "-o", "ConnectTimeout=5", "-o", "NumberOfPasswordPrompts=1",
                "-o", "StrictHostKeyChecking=yes", "-o", "HostKeyAlias=revival-qemu",
                "-o", f"UserKnownHostsFile={work / 'known-hosts'}",
                "-o", "PreferredAuthentications=password", "-o", "PubkeyAuthentication=no"]
        target = f"{user}@127.0.0.1"
        if kind == "sftp":
            call += ["-P", str(chosen), target]
        else:
            call += ["-T", "-p", str(chosen), target, action]
        with pexpect.spawn(kind, call, encoding="utf-8", timeout=12) as client:
            client.expect("password:")
            client.sendline(PASSWORD)
            yield client

    def transfer(user, action, *, expect_login=True, kind="sftp", endpoint_port=None):
        with session(user, action, kind=kind, endpoint_port=endpoint_port) as client:
            if kind == "ssh" or not expect_login:
                client.expect(pexpect.EOF)
                return client.before
            client.expect("sftp> ")
            client.sendline(action)
            client.expect("sftp> ")
            output = client.before
            client.sendline("bye")
            client.expect(pexpect.EOF)
            return output

    endpoint = f"https://{LAN}:8443"
    certificate = work / "https.crt"
    headers = work / "headers"

    def api(path, payload=None, cookie=None):
        args = ["curl", "--noproxy", "*", "-sS", "--max-time", "20",
                "--cacert", str(certificate), "--connect-to", f"{LAN}:8443:127.0.0.1:{https_port}",
                "-D", str(headers), "-w", "\n%{http_code}", endpoint + path]
        if cookie:
            args += ["--cookie", cookie]
        if payload is not None:
            args += ["-H", "Content-Type: application/json", "-H", f"Origin: {endpoint}",
                     "-H", "X-Revival-Admin: 1", "--data-binary", "@-"]
        response = subprocess.run(args, input=json.dumps(payload), text=True, capture_output=True,
                                  check=True, timeout=22)
        body, _, code = response.stdout.rpartition("\n")
        return int(code), json.loads(body) if body.startswith("{") else body

    def login(user, password):
        code, result = api("/api/session?action=login", {"username": user, "password": password})
        assert code == 200 and result["authenticated"], (code, result)
        cookie = SimpleCookie()
        cookie.load(next(row.split(": ", 1)[1] for row in headers.read_text().splitlines()
                         if row.lower().startswith("set-cookie: ")))
        return f"__Host-revival-session={cookie['__Host-revival-session'].value}"

    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    shell(guest, "mount -t proc proc /proc && mount -t sysfs sysfs /sys && mount -t tmpfs -o mode=0755 tmpfs /run && "
          "mkdir -p /dev/pts && mount -t devpts devpts /dev/pts && revival-state start && "
          "mount -t tmpfs -o mode=1777,nosuid,nodev tmpfs /tmp && "
          f"date -u -s '{now}' && "
          "busybox syslogd -O /run/messages -s 64 -b 1 && "
          f"ip link set eth0 up && ip addr add {LAN}/24 dev eth0 && printf 'eth0 {LAN} static\\n' >/run/interface")
    shell(guest, f"revival-web-provision initial {LAN} 10.0.2.2/32 && "
          "lighttpd -t -f /usr/share/revival-observer/lighttpd.conf")
    for user in ("fixture", "unlisted"):
        accounts("account-create", name=user)
        accounts("account-password", name=user, password=PASSWORD)
    accounts("group-create", name="readers")
    accounts("group-create", name="writers")
    accounts("group-members", name="readers", members=["fixture", "unlisted"])
    recipients = accounts("group-members", name="writers", members=["fixture", "unlisted"])
    gids = {group["name"]: group["gid"] for group in recipients["groups"]}
    users = {user["name"]: user["uid"] for user in recipients["users"]}

    shell(guest, 'mdadm --create /dev/md0 --metadata=1.0 --level=1 --raid-devices=2 --bitmap=none '
          f'--assume-clean --run /dev/sdb3 /dev/sdc3 && mkfs.ext4 -Fq -U {FILESYSTEM_UUID} /dev/md0 && '
          'mount /dev/md0 /srv/revival/data && cd /srv/revival/data && '
          'mkdir Published Upload Hidden && chmod 0777 Published Upload && '
          'printf readable >Published/hello && printf private >Hidden/secret && '
          'ln -s /Hidden/secret Published/escape && '
          '(umask 077; '
          'printf "%s %s %s %s %s\\n" "$(cat /sys/class/block/md0/diskseq)" "$(cat /sys/class/block/md0/dev)" '
          f'"$(mdadm --detail --export /dev/md0 | sed -n s/^MD_UUID=//p)" {FILESYSTEM_UUID} '
          '"$(awk \'$5=="/srv/revival/data" {print $1}\' /proc/self/mountinfo)" >/run/revival-raid-write.owner)')
    if private_md:
        # Simulate the POSIX layout only. No private backend, seal or
        # immutable flag is needed to exercise SFTP on the same filesystem.
        assert users["fixture"] == 3001 and gids["writers"] == 3102, (users, gids)
        anchor = ".revival:private"
        area = anchor + "/areas/g3102"
        shell(guest, f"cd /srv/revival/data && mkdir -p {area} && "
              f"chown 0:457 {anchor} && chmod 0710 {anchor} && "
              f"chown 0:0 {anchor}/areas && chmod 0711 {anchor}/areas && "
              f"chown 0:3102 {area} && chmod 2770 {area} && "
              f"printf private-fixture >{area}/marker && chown 3001:3102 {area}/marker && "
              f"chmod 0660 {area}/marker && "
              f"test \"$(stat -c '%u:%g:%a' {anchor})\" = 0:457:710 && "
              f"test \"$(stat -c '%u:%g:%a' {area})\" = 0:3102:2770 && "
              f"test \"$(stat -c '%u:%g:%a' {area}/marker)\" = 3001:3102:660 && "
              "id -G fixture | grep -qw 3102 && ! id -G fixture | grep -qw 457")
    shell(guest, "/usr/libexec/revival/sftp-volume && cd /")
    shell(guest, f"/usr/libexec/revival/remote-access supervise {LAN} >/run/remote.log 2>&1 & "
          'test "$!" -gt 1')
    shell(guest, "for n in 1 2 3 4 5; do grep -q ':08AE .* 0A ' /proc/net/tcp && break; sleep 1; done; "
          "grep -q ':08AE .* 0A ' /proc/net/tcp")
    pem = re.search(r"-----BEGIN CERTIFICATE-----.+?-----END CERTIFICATE-----",
                    shell(guest, f"cat {STATE}/observer/server.crt"), re.S)
    certificate.write_text(pem.group() + "\n")
    shell(guest, f"revival-observer {LAN} --state >/run/observer.log 2>&1 & test \"$!\" -gt 1")
    shell(guest, "for n in 1 2 3 4 5 6 7; do grep -q ':20FB .* 0A ' /proc/net/tcp && break; sleep 1; done; "
          "grep -q ':20FB .* 0A ' /proc/net/tcp")
    start = config("revivalctl sftp get")
    assert start["available"] and not start["enabled"] and not start["active"], start
    assert start["port"] == 2223 and start["active_port"] is None, start
    path = "/api/sftp-data"
    assert api(path)[0] in (401, 403)
    unprivileged = api(path, cookie=login("fixture", PASSWORD))
    assert unprivileged[0] in (401, 403), unprivileged
    admin = login("admin", "admin")
    assert api(path, cookie=admin) == (200, start)
    desired = {"enabled": True, "accounts": [users["fixture"]], "revision": start["revision"],
               "shares": [{"name": "Public", "directory": "Published",
                           "groups": [{"gid": gids["readers"], "permission": "read"}]},
                          {"name": "Write", "directory": "Upload",
                           "groups": [{"gid": gids["writers"], "permission": "write"}]}]}
    save = path + "?action=save"
    assert api(save, {**desired, "shares": []}, admin) == (
        400, {"error": "sftp_requires_volume_and_account"})
    assert api(save, {**desired, "port": 1023}, admin) == (400, {"error": "invalid_sftp_port"})
    assert api(save, {**desired, "port": 2222}, admin) == (409, {"error": "sftp_port_reserved"})
    status, active = api(path + "?action=save", desired, admin)
    assert status == 200 and active["enabled"] and active["active_port"] == 2223, (status, active)
    print("PASS HTTPS admin read and save, ordinary account and anonymous request rejected")
    config(f"{SFTP} save", desired, expected=3)
    output = shell(guest, f"/usr/libexec/revival/sftp-keygen -y -f {STATE}/sftp-host-ed25519")
    key = next(line.strip() for line in output.splitlines() if line.startswith("ssh-ed25519 "))
    (work / "known-hosts").write_text(f"revival-qemu {key}\n")
    desired["revision"] = active["revision"]
    assert api(save, {**desired, "port": 8443}, admin) == (409, {"error": "sftp_port_in_use"})
    assert api(path, cookie=admin) == (200, active)
    assert "Public" in transfer("fixture", "ls -1 /")

    if private_md:
        listing = transfer("fixture", "ls -1a /")
        assert "Write" in listing and anchor not in listing and "Privato-3102" not in listing, listing
        grant = desired["shares"][1]["groups"]
        for directory in (anchor, area):
            direct = {"name": "Direct", "directory": directory, "groups": grant}
            assert api(save, {**desired, "shares": [direct]}, admin) == (
                400, {"error": "invalid_sftp_policy"})
            assert api(path, cookie=admin) == (200, active)
        # Even with an explicit RW grant on the entire volume, this file's
        # owner is not a member of the private SMB traversal group.
        whole = {"name": "Whole", "directory": "", "groups": grant}
        status, expanded = api(save, {**desired, "shares": [whole]}, admin)
        assert status == 200 and expanded["active_port"] == 2223, (status, expanded)
        sample = work / "ordinary"
        sample.write_bytes(b"ordinary")
        transfer("fixture", f"put {sample} /Whole/Upload/control")
        shell(guest, "test $(cat /srv/revival/data/Upload/control) = ordinary")
        entry = transfer("fixture", "ls -1a /Whole")
        assert "Published" in entry and anchor in entry, entry
        transfer("fixture", f"get /Whole/Upload/control {work / 'control'}")
        assert (work / "control").read_bytes() == sample.read_bytes()
        for action in (f"get /Whole/{area}/marker {work / 'private-copy'}",
                       f"put {sample} /Whole/{area}/denied"):
            denied = transfer("fixture", action)
            # OpenSSH may report an inaccessible path as missing during
            # remote glob expansion. Check the actual read/write effects too.
            assert any(msg in denied.lower() for msg in
                       ("permission denied", "not found", "no such file")), denied
        assert not (work / "private-copy").exists()
        shell(guest, f"cd /srv/revival/data && test $(cat {area}/marker) = private-fixture && "
              f"test ! -e {area}/denied && cd /")
        status, reverted = api(save, {**desired, "revision": expanded["revision"]}, admin)
        assert status == 200 and reverted == active, (status, reverted)
        print("PASS SFTP private MD, direct policy rejected, whole-volume grant exposes anchor name only, "
              "member and file owner denied read/write")

    ssh = config("revivalctl remote status")
    preview = config("revivalctl remote trial", {"enabled": True, "port": 2244, "revision": ssh["revision"]})
    assert api(save, {**desired, "port": 2244}, admin) == (409, {"error": "sftp_port_reserved"})
    config("revivalctl remote cancel", {"token": preview["trial"]["token"]})

    status, moved = api(save, {**desired, "port": 2243}, admin)
    assert status == 200 and moved["port"] == moved["active_port"] == 2243, (status, moved)
    assert moved["shares"] == active["shares"] and moved["accounts"] == active["accounts"]
    shell(guest, "! grep -q ':08AF .* 0A ' /proc/net/tcp && grep -q ':08C3 .* 0A ' /proc/net/tcp")
    assert "Public" in transfer("fixture", "ls -1 /", endpoint_port=alternate)
    assert api(save, {**desired, "revision": moved["revision"]}, admin) == (200, moved)
    record = config(f"cat {STATE}/sftp-access.json")
    assert record == {key: desired[key] for key in ("enabled", "accounts", "shares")}, record
    assert config(f"cat {STATE}/sftp-data-port.json") == {"port": 2243}
    shell(guest, f"{SFTP} stop")
    assert config(f"{SFTP} get")["active_port"] is None
    for data_port in (2243, 2223):
        denied = config("revivalctl remote trial", {"enabled": True, "port": data_port, "revision": ssh["revision"]},
                        expected=3)
        assert denied["error"] == "port" and "SFTP dati" in denied["message"]
    # Simulate both sides of an interrupted write between the sidecar and the legacy policy.
    canonical = json.dumps(record, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    digest = sha256((canonical + "\n\n0").encode()).hexdigest()
    for anchor, expected in (("9" * 64, 2243), (digest, 2245)):
        proposal = json.dumps({"policy": anchor, "port": 2245, "previous_port": 2243})
        shell(guest, f"printf '%s' {shlex.quote(proposal)} > {STATE}/sftp-data-port.json")
        observed = config(f"{SFTP} get")
        assert observed["port"] == expected and observed["shares"] == record["shares"]
    shell(guest, f"printf '%s' '{{\"port\":2243}}' > {STATE}/sftp-data-port.json")
    shell(guest, f"{SFTP} start")
    assert config(f"{SFTP} get")["active_port"] == 2243
    assert "Public" in transfer("fixture", "ls -1 /", endpoint_port=alternate)
    if "fixture-legacy-ready" in shell(guest, "test ! -x /usr/libexec/revival/sftp-data-legacy-fixture || echo fixture-legacy-ready"):
        legacy = config("/usr/libexec/revival/sftp-data-legacy-fixture get")
        assert legacy["enabled"] and legacy["port"] == 2223 and legacy["shares"] == record["shares"]
    # A launcher interrupted before committing p2 can leave its old listener alive.
    shell(guest, f"printf '%s' '{{\"port\":2223}}' > {STATE}/sftp-data-port.json")
    interrupted = config(f"{SFTP} get")
    assert interrupted["port"] == 2223 and interrupted["active_port"] == 2243
    status, recovered = api(save, {**desired, "revision": interrupted["revision"]}, admin)
    assert status == 200 and recovered["port"] == recovered["active_port"] == 2223, (status, recovered)
    shell(guest, f"printf '%s' '{{\"port\":2243}}' > {STATE}/sftp-data-port.json && {SFTP} start")
    assert config(f"{SFTP} get")["active_port"] == 2243

    # An administrator on the legacy default from before this upgrade can keep it.
    old_ssh = json.dumps({"enabled": True, "port": 2223, "revision": "7" * 64})
    shell(guest, f"(umask 077; printf '%s' {shlex.quote(old_ssh)} > {STATE}/remote-ssh.json) && "
          "for n in 1 2 3 4 5; do grep -q ':08AF .* 0A ' /proc/net/tcp && break; sleep 1; done; "
          "grep -q ':08AF .* 0A ' /proc/net/tcp")
    assert config("revivalctl remote status")["ssh"]["port"] == 2223
    shell(guest, f"{SFTP} stop && {SFTP} start")
    assert config(f"{SFTP} get")["active_port"] == 2243
    assert "Public" in transfer("fixture", "ls -1 /", endpoint_port=alternate)
    assert api(save, {**desired, "port": 2223, "revision": moved["revision"]}, admin) == (
        409, {"error": "sftp_port_reserved"})
    shell(guest, f"unlink {STATE}/remote-ssh.json && "
          "for n in 1 2 3 4 5; do grep -q ':08AE .* 0A ' /proc/net/tcp && break; sleep 1; done; "
          "grep -q ':08AE .* 0A ' /proc/net/tcp")
    status, restored = api(save, {**desired, "port": 2223, "revision": moved["revision"]}, admin)
    assert status == 200 and restored["active_port"] == 2223, (status, restored)
    print("PASS SFTP prerequisites, default and alternate ports, SSH reservation, occupied endpoint and rollback schema")

    root_dir = transfer("fixture", "ls -1 /")
    assert "Public" in root_dir and "Write" in root_dir and "Hidden" not in root_dir, root_dir
    assert "Permission denied" in transfer("unlisted", "ls", expect_login=False)
    assert "Permission denied" in transfer("root", "ls", expect_login=False)
    assert "allows sftp connections only" in transfer("fixture", "id -u", kind="ssh")
    payload = work / "payload"
    payload.write_bytes(bytes(range(256)) * 1024)
    incoming = work / "incoming"
    transfer("fixture", f"get /Public/hello {incoming}")
    assert incoming.read_bytes() == b"readable"
    assert "No such file" in transfer("fixture", f"get /Public/escape {work / 'exposed'}")
    assert not (work / "exposed").exists()
    transfer("fixture", f"put {payload} /Public/denied")
    shell(guest, "test ! -e /srv/revival/data/Published/denied")
    transfer("fixture", f"put {payload} /Write/roundtrip")
    transfer("fixture", f"get /Write/roundtrip {incoming}")
    assert incoming.read_bytes() == payload.read_bytes()
    print("PASS ARM SFTP opt-in, Linux group grants, read-only bind, binary round trip and shell isolation")

    # Hold a real check on the disposable mirror while exercising the listener.
    md = "/sys/class/block/md0/md"
    transition_lock = "flock -x /run/revival-raid-startup.lock"
    with session("fixture") as established:
        established.expect_exact("sftp> ")
        shell(guest, f"cd {md} && grep -Fx max sync_max && echo 2048 >sync_max && "
              "echo check >sync_action && grep -Fx check sync_action && grep -Fx 0 mismatch_cnt && cd /")
        assert config(f"{SFTP} get") == restored
        assert config(f"{transition_lock} {SFTP} start", expected=3)["error"] == "sftp_busy"
        assert config(f"{transition_lock} {SFTP} save", {**desired, "revision": restored["revision"]},
                      expected=3)["error"] == "sftp_busy"
        established.sendline(f"put {payload} /Write/during-check")
        established.expect_exact("sftp> ")
        transfer("fixture", f"get /Write/during-check {incoming}")
        assert sha256(incoming.read_bytes()).digest() == sha256(payload.read_bytes()).digest()
        established.sendline("bye")
        established.expect(pexpect.EOF)
    shell(guest, f"{SFTP} stop && {SFTP} start && grep -Fx check {md}/sync_action")
    assert config(f"{SFTP} get") == restored
    assert "Public" in transfer("fixture", "ls -1 /")
    shell(guest, f"cd {md} && echo idle >sync_action && echo max >sync_max && cd /")
    print("PASS SFTP established and new sessions during an MD check, transition-lock contention and later start")

    accounts("group-members", name="writers", members=["unlisted"])
    output = transfer("fixture", "ls -1 /")
    assert "Public" in output and "Write" not in output
    accounts("group-members", name="readers", members=["unlisted"])
    assert not config(f"{SFTP} get")["active"]
    accounts("group-members", name="readers", members=["fixture", "unlisted"])
    assert config(f"{SFTP} get")["active"]
    shell(guest, f"touch {STATE}/storage-layout-hold && {SFTP} stop && "
          f"cd / && umount /srv/revival/data && {SFTP} start && ! {SFTP} config-active")
    assert not config(f"{SFTP} get")["available"]
    shell(guest, f"rm {STATE}/storage-layout-hold && mount /dev/md0 /srv/revival/data && "
          "id=$(awk -v path=/srv/revival/data '$5==path {print $1}' /proc/self/mountinfo) && "
          'sed -i "s/ [0-9][0-9]*$/ $id/" '
          f"/run/revival-raid-write.owner && {SFTP} start")
    assert config(f"{SFTP} get")["active"]
    current = config(f"{SFTP} get")
    desired.update(enabled=False, revision=current["revision"])
    assert not config("revivalctl sftp save", desired)["active"]
    shell(guest, "grep -q ':08AE .* 0A ' /proc/net/tcp && ! grep -q ':08AF .* 0A ' /proc/net/tcp")
    print("PASS revision conflict, account/group refresh, mount loss and recovery, disable and admin listener")


def run(args, work, log):
    image = work / "system.raw"
    subprocess.run(["cp", "--reflink=auto", "--sparse=always", args.disk, image], check=True)
    subprocess.run(["dd", f"if={args.root}", f"of={image}", "bs=1M", "seek=1",
                    "conv=notrunc", "status=none"], check=True)
    uuid = RAID["debugfs"](args.root, "cat /etc/revival/state-uuid").stdout.strip()
    state = work / "state.ext4"
    with state.open("wb") as stream:
        stream.truncate(256 * RAID["MIB"])
    subprocess.run(["mkfs.ext4", "-Fq", "-U", uuid, "-E", "root_owner=0:0,root_perms=0700", state], check=True)
    subprocess.run(["dd", f"if={state}", f"of={image}", "bs=1M", "seek=129",
                    "conv=notrunc,sparse", "status=none"], check=True)
    tree = subprocess.check_output([args.dtc, "-q", "-I", "dtb", "-O", "dts",
                                    args.images / "versatile-pb.dtb"], text=True)
    dtb = work / "seeded.dtb"
    tree = tree.replace("\tchosen {", f"\tchosen {{\n\t\trng-seed = [{os.urandom(64).hex(' ')}];")
    subprocess.run([args.dtc, "-q", "-I", "dts", "-O", "dtb", "-o", dtb, "-"],
                   check=True, text=True, input=tree)
    port, alternate, https_port = (PHASE5["port_on_loopback"]() for _ in range(3))
    machine = [
        "-M", "versatilepb", "-cpu", "arm926", "-m", "256", "-nographic", "-no-reboot",
        "-audio", "none", "-monitor", "none", "-snapshot", "-kernel", str(args.images / "zImage"),
        "-dtb", str(dtb), "-drive", f"file={image},if=scsi,format=raw",
        "-append", "root=/dev/sda1 rootwait ro rootflags=noload console=ttyAMA0,115200 init=/bin/sh panic=-1",
        "-netdev", f"user,id=lan,restrict=on,hostfwd=tcp:127.0.0.1:{port}-{LAN}:2223,"
                   f"hostfwd=tcp:127.0.0.1:{alternate}-{LAN}:2243,"
                   f"hostfwd=tcp:127.0.0.1:{https_port}-{LAN}:8443",
        "-device", "rtl8139,netdev=lan,romfile=", "-device", "lsi53c895a,id=fixture",
    ]
    for index in range(2):
        disk = work / f"raid-{index}.raw"
        RAID["mbr_disk"](disk, 64 * RAID["MIB"], [(0, 0, 0), (0, 0, 0), (0xfd, 2048, 129024)])
        machine += ["-drive", f"id=md{index},file={disk},format=raw,if=none",
                    "-device", f"scsi-hd,bus=fixture.0,drive=md{index},serial=REVIVAL-FIXTURE-{index}"]
    with pexpect.spawn(str(args.qemu), machine, encoding="utf-8", codec_errors="replace", timeout=65) as guest:
        guest.logfile_read = log
        guest.expect(r"# $")
        try:
            check(guest, work, port, alternate, https_port, args.private_md)
        except Exception:
            shell(guest, "cat /run/messages /run/observer.log 2>/dev/null; ps; cat /proc/net/tcp")
            raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("qemu", "root", "disk", "images", "dtc", "console"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--private-md", action="store_true", help="Exercise private SMB directory modes on MD")
    args = parser.parse_args()
    with TemporaryDirectory(prefix="revival-sftp-qemu-") as directory, args.console.open("w") as log:
        run(args, Path(directory), log)


if __name__ == "__main__":
    main()
