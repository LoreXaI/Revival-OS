#!/usr/bin/env python3
"""Exercise real ARM Dropbear and optional Telnet on disposable QEMU media."""

import argparse
import json
import os
from pathlib import Path
import runpy
import secrets
import shlex
import socket
import subprocess
import time
from tempfile import TemporaryDirectory

import pexpect

HERE = Path(__file__).resolve().parent
PHASE5 = runpy.run_path(str(HERE.parents[1] / "phase5/test-services-qemu.py"))
shell, put_text = PHASE5["shell"], PHASE5["put_text"]
REMOTE = "/usr/libexec/revival/remote-access"
STATE = "/var/lib/revival-state"
LAN = "10.0.2.15"
PORTS = (2222, 2224, 2323)


def new_disk(args, work):
    root, disk, overlay = (work / name for name in ("root.ext4", "disk.raw", "overlay"))
    for original, clone in ((args.root, root), (args.disk, disk)):
        subprocess.run(["cp", "--reflink=auto", "--sparse=always", original, clone], check=True)
    overlay.mkdir()
    subprocess.run([HERE / "install-remote-access.sh", overlay, args.cc,
                    args.jansson, args.telnet], check=True)
    subprocess.run(["install", "-D", "-m", "0755", HERE.parent / "revival-state",
                    overlay / "usr/sbin/revival-state"], check=True)
    for directory in ("usr/libexec/revival/telnet", "usr/libexec/revival/config/adapters",
                      "usr/libexec/revival/config/domains"):
        subprocess.run(["debugfs", "-w", "-R", f"mkdir /{directory}", root], capture_output=True)
    for item in sorted(overlay.rglob("*")):
        if not item.is_file():
            continue
        target = "/" + item.relative_to(overlay).as_posix()
        for op in (f"rm {target}", f"write {item} {target}", f"set_inode_field {target} uid 0",
                   f"set_inode_field {target} gid 0", f"set_inode_field {target} mode 0{item.stat().st_mode:o}"):
            subprocess.run(["debugfs", "-w", "-R", op, root], capture_output=True, check=True)
        result = subprocess.check_output(["debugfs", "-R", f"stat {target}", root], stderr=subprocess.DEVNULL)
        assert b"Type: regular" in result, target
    subprocess.run(["dd", f"if={root}", f"of={disk}", "bs=1M", "seek=1", "conv=notrunc", "status=none"],
                   check=True)
    return disk


def telnet(port, password, success):
    def receive_until(stream, marker):
        seen = bytearray()
        while marker not in seen and len(seen) < 8192:
            data = stream.recv(1024)
            if not data:
                break
            seen.extend(data)
        return seen

    with socket.create_connection(("127.0.0.1", port), timeout=8) as stream:
        received = receive_until(stream, b"Password laboratorio: ")
        assert b"Password laboratorio: " in received, bytes(received)
        stream.sendall(password.encode() + b"\r\n")
        if success:
            stream.sendall(b"echo UID=$(id -u); exit\r\n")
            report = receive_until(stream, b"UID=453")
            assert b"UID=453" in report, bytes(report)
        else:
            assert b"UID=" not in receive_until(stream, b"UID=")


def test(args, work):
    disk = new_disk(args, work)
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", work / "fixture-key"], check=True)
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", work / "untrusted-key"], check=True)
    chosen = {port: PHASE5["port_on_loopback"]() for port in PORTS}
    forwards = "".join(f",hostfwd=tcp:127.0.0.1:{host}-{LAN}:{guest}" for guest, host in chosen.items())
    tree = subprocess.check_output([args.dtc, "-q", "-I", "dtb", "-O", "dts", args.dtb], text=True)
    dtb = work / "seeded.dtb"
    tree = tree.replace("\tchosen {", f"\tchosen {{\n\t\trng-seed = [{os.urandom(64).hex(' ')}];")
    subprocess.run([args.dtc, "-q", "-I", "dts", "-O", "dtb", "-o", dtb, "-"],
                   check=True, text=True, input=tree)
    command = [
        "-M", "versatilepb", "-cpu", "arm926", "-m", "256", "-nographic", "-no-reboot",
        "-audio", "none", "-monitor", "none", "-snapshot", "-kernel", str(args.kernel),
        "-dtb", str(dtb), "-drive", f"file={disk},if=scsi,format=raw",
        "-append", "console=ttyAMA0,115200 root=/dev/sda1 rootwait ro rootflags=noload init=/bin/sh panic=-1",
        "-netdev", "user,id=lan,restrict=on" + forwards, "-device", "rtl8139,netdev=lan,romfile=",
    ]
    guest = pexpect.spawn(str(args.qemu), command, encoding="utf-8", codec_errors="replace", timeout=55)
    try:
        guest.expect(r"# $")
        shell(guest, "mount -t proc proc /proc && mount -t sysfs sysfs /sys && mount -t tmpfs tmpfs /run && "
              "if ! grep -qw devpts /proc/mounts; then mkdir -p /dev/pts && mount -t devpts devpts /dev/pts; fi && "
              "mkdir -m 0700 /run/revival-log && "
              "busybox syslogd -O /run/revival-log/messages -s 64 -b 1 && "
              f"ip link set eth0 up && ip addr add {LAN}/24 dev eth0")
        put_text(guest, "/run/authorized_keys", (work / "fixture-key.pub").read_text())
        shell(guest, "chmod 0600 /run/authorized_keys && "
              "mount -o bind /run/authorized_keys /root/.ssh/authorized_keys")
        output = shell(guest, "dropbearkey -y -f /etc/dropbear/host_key | grep '^ssh-'")
        key = next(line.strip() for line in output.splitlines() if line.startswith("ssh-"))
        known = work / "known-hosts"
        known.write_text(f"revival-qemu {key}\n")
        shell(guest, f"PATH=/bin:/sbin {REMOTE} supervise {LAN} >/run/remote.log 2>&1 & echo $! >/run/remote.pid")
        shell(guest, "for n in 1 2 3 4 5; do grep -q ':08AE .* 0A ' /proc/net/tcp && break; sleep 1; done; "
              "grep -q ':08AE .* 0A ' /proc/net/tcp")

        def ssh_options(identity):
            return ["-F", "/dev/null", "-o", "BatchMode=yes", "-o", "ConnectTimeout=5",
                    "-o", "IdentitiesOnly=yes", "-o", "StrictHostKeyChecking=yes", "-o", "HostKeyAlias=revival-qemu",
                    "-o", f"UserKnownHostsFile={known}", "-i", str(work / identity)]

        def ssh(port, action):
            call = ["ssh", "-T", *ssh_options("fixture-key"), "-p", str(chosen[port]), "root@127.0.0.1", action]
            return subprocess.run(call, capture_output=True, text=True, timeout=10)

        def sftp(port, identity, batch):
            call = ["sftp", "-N", "-b", "-", *ssh_options(identity), "-P", str(chosen[port]), "root@127.0.0.1"]
            return subprocess.run(call, capture_output=True, text=True, input=batch, timeout=10)

        def status():
            output = shell(guest, "/usr/sbin/revivalctl remote status")
            return next(json.loads(line) for line in output.splitlines() if line.startswith("{"))

        assert ssh(2222, "id -u").stdout.strip() == "0"
        assert status()["sftp"]["active_port"] == 2222
        payload = work / "payload.bin"
        retrieved = work / "retrieved.bin"
        payload.write_bytes(b"Revival SFTP fixture\n" * 4096)
        denied = sftp(2222, "untrusted-key", "ls\n")
        assert denied.returncode != 0 and "Permission denied" in denied.stderr, denied
        transfer = sftp(2222, "fixture-key", f"put {payload} /run/sftp.bin\nget /run/sftp.bin {retrieved}\n")
        assert transfer.returncode == 0 and retrieved.read_bytes() == payload.read_bytes(), transfer
        log_lines = shell(guest, "/usr/sbin/revivalctl logs")
        log = next(json.loads(line)["text"] for line in log_lines.splitlines() if line.startswith("{"))
        assert any("dropbear" in line and "Pubkey auth succeeded" in line for line in log.splitlines()), log
        assert any("dropbear" in line and "before auth" in line for line in log.splitlines()), log
        print("PASS ARM SFTP key rejection, binary round trip and shared authentication log")
        body = shlex.quote(json.dumps({"revision": "0" * 64, "enabled": True, "port": 2224}))
        shell(guest, f"result=0; printf '%s' {body} | {REMOTE} trial >/run/trial-before-state.json || result=$?; "
              "test \"$result\" = 4 && grep -Fq '\"error\":\"state\"' /run/trial-before-state.json && "
              "test -x /usr/bin/id && test ! -x /bin/id && test ! -x /sbin/id && "
              f"/usr/sbin/revival-state start && PATH=/bin:/sbin /usr/sbin/revival-state require && "
              f"test ! -e {STATE}/remote-ssh.json")
        shell(guest, f"printf '%s' {body} | {REMOTE} trial | grep -q 'seconds_left'")
        assert status()["sftp"]["trial_active_port"] == 2224
        assert ssh(2222, "id -u").stdout.strip() == "0"
        assert sftp(2224, "fixture-key", "ls /run/sftp.bin\n").returncode == 0
        result = ssh(2224, f'set -- $SSH_CONNECTION; {REMOTE} confirm from-ssh "$4" </dev/null')
        assert result.returncode == 0 and json.loads(result.stdout)["ssh"]["port"] == 2224, result.stderr
        shell(guest, "for n in 1 2 3 4 5; do grep -q ':08AE .* 0A ' /proc/net/tcp || break; sleep 1; done; "
              "! grep -q ':08AE .* 0A ' /proc/net/tcp")
        assert ssh(2224, "id -u").stdout.strip() == "0"
        print("PASS ARM Dropbear pinned before p2 with restricted PATH, trial after mount, candidate confirms, old port retires")

        shell(guest, f"{REMOTE} status | grep -q '\"supported\":true' && "
              "! grep -q ':0913 .* 0A ' /proc/net/tcp")
        doc = status()
        password = secrets.token_hex(16)
        credential = shlex.quote(json.dumps({"revision": doc["revision"], "password": password}))
        shell(guest, f"printf '%s' {credential} | {REMOTE} telnet-password | grep -q '\"credential_configured\":true'",
              password=password)
        shell(guest, f"{REMOTE} telnet-configure true 2323 && "
              "for n in 1 2 3 4 5; do grep -q ':0913 .* 0A ' /proc/net/tcp && break; sleep 1; done; "
              "grep -q '0F02000A:0913 .* 0A ' /proc/net/tcp && ! grep -q '00000000:0913 ' /proc/net/tcp")
        telnet(chosen[2323], "wrong-" + password, False)
        time.sleep(1)
        telnet(chosen[2323], password, True)
        shell(guest, f"{REMOTE} telnet-stop && ! grep -q ':0913 .* 0A ' /proc/net/tcp")
        assert ssh(2224, "id -u").stdout.strip() == "0"
        print("PASS ARM Telnet optional and off by default, LAN bind, dedicated password, uid 453, stop preserves SSH")
    finally:
        guest.close(force=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("qemu", "kernel", "dtb", "dtc", "root", "disk", "cc", "jansson", "telnet"):
        path_type = (lambda value: Path(value).absolute()) if key == "cc" else (lambda value: Path(value).resolve())
        parser.add_argument("--" + key, required=True, type=path_type)
    args = parser.parse_args()
    with TemporaryDirectory(prefix="revival-remote-qemu-") as directory:
        test(args, Path(directory))


if __name__ == "__main__":
    main()
