#!/usr/bin/env python3
"""Boot and test the ARMv5 lab with temporary QEMU disk overlays."""

import argparse
import hashlib
import os
from pathlib import Path
import shlex
import socket
import subprocess
import tempfile

import pexpect


def free_local_port():
    with socket.create_server(("127.0.0.1", 0)) as probe:
        return probe.getsockname()[1]


def run(argv, **kwargs):
    return subprocess.run(argv, text=True, check=True, timeout=30, **kwargs)


def test(qemu, images, console):
    with tempfile.TemporaryDirectory(prefix="revival-qemu-") as tmp:
        work = Path(tmp)
        fixture = work / "input.bin"
        fixture.write_bytes(bytes(range(256)) * 4096)
        received = work / "output.bin"
        authorized_key = work / "client"
        known_hosts = work / "known_hosts"
        raid_disks = (work / "raid-a.img", work / "raid-b.img")
        for disk in raid_disks:
            with disk.open("wb") as target:
                target.truncate(32 * 1024 * 1024)
        run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "revival-qemu", "-f", str(authorized_key)])
        port = free_local_port()
        command = [
            "-M", "versatilepb", "-cpu", "arm926", "-m", "256", "-nographic", "-no-reboot",
            "-kernel", str(images / "zImage"), "-dtb", str(images / "versatile-pb.dtb"),
            "-drive", f"file={images / 'rootfs.ext4'},if=scsi,format=raw",
            "-append", "rootwait root=/dev/sda console=ttyAMA0,115200",
            "-netdev", f"user,id=lab,restrict=on,hostfwd=tcp:127.0.0.1:{port}-:22",
            "-device", "rtl8139,netdev=lab,romfile=", "-snapshot",
            "-audio", "none",
        ]
        for disk in raid_disks:
            command += ["-drive", f"file={disk},if=scsi,format=raw"]
        guest = pexpect.spawn(qemu, command, encoding="utf-8", codec_errors="replace", timeout=120)
        guest.logfile_read = console

        def send(shell):
            guest.sendline(shell + "; printf '\\nREVIVAL_RESULT_%d\\n' $?")
            guest.expect(r"\r*\nREVIVAL_RESULT_(\d+)\r*\n", timeout=45)
            code = int(guest.match.group(1))
            if code:
                raise RuntimeError(f"guest command failed ({code}): {shell}")
            return guest.before

        try:
            guest.expect("revival-lab login:")
            guest.sendline("root")
            guest.expect(r"# $", timeout=15)
            send("uname -r; uname -m; mount | grep ' / '; grep -E 'MemTotal|MemAvailable' /proc/meminfo")
            send("busybox | head -1; dropbear -V; lua -v; qcontrol -V; mdadm --version; smartctl --version | head -1; ls -l /usr/libexec/sftp-server")
            send("lua -e 'assert(loadfile(\"/usr/share/qcontrol/ts41x.lua\"))'")
            send("printf '%s\\n' 'register(\"system-status\")' 'function system_status(s) assert(s == \"start\"); print(\"REVIVAL_QCONTROL_LUA_OK\") end' >/tmp/mock.lua")
            send("qcontrol --direct -c /tmp/mock.lua system-status start | grep REVIVAL_QCONTROL_LUA_OK")
            send("test ! -e /var/run/qcontrol.sock && test ! -e /etc/qcontrol.conf")
            send("test -b /dev/sdb && test -b /dev/sdc && mkdir /tmp/labraid")
            send("mdadm --create /dev/md0 --metadata=1.2 --level=1 --raid-devices=2 --assume-clean --run /dev/sdb /dev/sdc")
            send("mkfs.ext4 -q -F /dev/md0 && mount /dev/md0 /tmp/labraid && echo revival >/tmp/labraid/probe && cat /tmp/labraid/probe && cat /proc/mdstat")
            send("umount /tmp/labraid && mdadm --stop /dev/md0")
            key = shlex.quote(authorized_key.with_suffix(".pub").read_text().strip())
            send(f"umask 077; mkdir -p /root/.ssh; printf '%s\\n' {key} >/root/.ssh/authorized_keys")
            send("test -s /etc/dropbear/dropbear_ed25519_host_key || dropbearkey -t ed25519 -f /etc/dropbear/dropbear_ed25519_host_key")
            host_output = send("dropbearkey -y -f /etc/dropbear/dropbear_ed25519_host_key")
            public = next(
                line for line in host_output.splitlines()
                if line.startswith("ssh-ed25519 ")
            )
            known_hosts.write_text(f"[127.0.0.1]:{port} {public}\n")
            args = [
                "-F", "/dev/null", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
                "-o", f"UserKnownHostsFile={known_hosts}", "-o", "IdentitiesOnly=yes",
                "-o", "ConnectTimeout=20", "-o", "IdentityAgent=none", "-i", str(authorized_key),
            ]
            send("ip addr show eth0; netstat -lnt; ps | grep dropbear; cat /proc/sys/kernel/random/entropy_avail")
            try:
                run(["ssh", "-v", "-p", str(port), *args, "root@127.0.0.1", "uname -r"])
            except subprocess.CalledProcessError:
                send("logread | tail -30")
                raise
            no_key = subprocess.run(
                ["ssh", "-p", str(port), *args, "-o", "PubkeyAuthentication=no", "root@127.0.0.1", "true"],
                text=True, capture_output=True, timeout=10,
            )
            if no_key.returncode != 255 or "Permission denied (publickey)" not in no_key.stderr:
                raise RuntimeError(no_key.stderr)
            print("SSH Ed25519 with pinned host key and denial without key: PASS")
            batch = f"put {fixture} /tmp/fixture.bin\nget /tmp/fixture.bin {received}\n"
            run(["sftp", "-P", str(port), *args, "-b", "-", "root@127.0.0.1"], input=batch)
            assert fixture.read_bytes() == received.read_bytes()
            print("SFTP SHA-256", hashlib.sha256(received.read_bytes()).hexdigest())
            guest.sendline("poweroff")
            guest.expect([r"reboot: [^\r\n]*?(System halted|Power down)", pexpect.EOF], timeout=30)
            print("QEMU ARM926, SSH and SFTP, disposable RAID1/ext4, Qcontrol with Lua stub: PASS")
        finally:
            guest.close(force=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("images", type=Path)
    parser.add_argument("--qemu", default=os.environ.get("QEMU_SYSTEM_ARM", "qemu-system-arm"))
    parser.add_argument("--console", type=Path, required=True)
    args = parser.parse_args()
    with args.console.open("w") as log:
        test(args.qemu, args.images.resolve(), log)
