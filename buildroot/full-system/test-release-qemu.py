#!/usr/bin/env python3
"""Boot the exact two-partition USB candidate and check the administrative path."""

import argparse
import hashlib
import os
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile
import time


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def make_disk(root, state, disk):
    sector = 512
    root_start = 2048
    if root.stat().st_size != 128 * 1024**2 or state.stat().st_size != 256 * 1024**2:
        raise ValueError("Expected release layout of 128 MiB root and 256 MiB state")
    root_sectors = root.stat().st_size // sector
    state_start = root_start + root_sectors
    state_sectors = state.stat().st_size // sector
    with disk.open("xb") as stream:
        stream.truncate(512 * 1024**2)
    subprocess.run(
        ["sfdisk", "--quiet", str(disk)], check=True, text=True,
        input=f"label: gpt\nstart={root_start},size={root_sectors},type=linux\n"
              f"start={state_start},size={state_sectors},type=linux\n",
    )
    with disk.open("r+b") as target:
        for image, start in ((root, root_start), (state, state_start)):
            with image.open("rb") as stream:
                target.seek(start * sector)
                shutil.copyfileobj(stream, target, length=1024**2)


def check_root(root, disk):
    remaining = root.stat().st_size
    digest = hashlib.sha256()
    with disk.open("rb") as stream:
        stream.seek(1024**2)
        while remaining:
            data = stream.read(min(remaining, 1024**2))
            if not data:
                raise ValueError("Truncated root partition in virtual disk")
            digest.update(data)
            remaining -= len(data)
    if digest.hexdigest() != sha256(root):
        raise ValueError("Boot or services altered the root partition")
    print("PASS root partition SHA-256 unchanged", flush=True)


def free_local_port():
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


def check_guest(ssh, expected_marker, stable):
    command = r"""
        set -eu
        grep ' / ext4 ro,[^ ]*norecovery ' /proc/mounts
        /usr/sbin/revival-state require
        test "$(/usr/bin/id -u revival-observer)" = 1001
        test ! -e /etc/init.d/S50lighttpd
        test -x /usr/sbin/revival-raid-read-only
        test -x /usr/libexec/sftp-server
        test -r /etc/revival/release
        for command in smbd rpc.nfsd rsync mdadm smartctl e2fsck qcontrol upsd; do
            if ! command -v "$command"; then
                printf 'Missing integrated package command: %s\n' "$command" >&2
                exit 1
            fi
        done
        /usr/sbin/lighttpd -V | grep 'lighttpd/.*(ssl)'
        TERM=vt100 /usr/bin/rtorrent -h 2>&1 | grep -i rtorrent | head -1
        readlink /proc/1/exe
        if grep -Eq '^md[0-9]+[[:space:]]*:' /proc/mdstat; then exit 1; fi
        listeners=$(netstat -lnt)
        if printf "%s\n" "$listeners" | grep -Eq ':(111|139|445|2049|3306|5000|6881|8443)[[:space:]]'; then exit 1; fi
        if [ "${2:-}" = stable ]; then
            grep -Ex '[0-9]+\.[0-9]+-stable(-rc[0-9]+)?' /etc/revival/release
            test ! -e /var/lib/revival-state/chassis-startup
            for attempt in 1 2 3 4 5; do
                test -s /run/revival-supervision/snapshot && break
                sleep 1
            done
            /usr/sbin/revival-supervise status | grep -Fx mode=normal
            /usr/sbin/revival-supervise status | grep -Fx raid=absent
            /usr/sbin/revival-supervise maintenance
            /usr/sbin/revival-supervise status | grep -Fx mode=maintenance
            /usr/sbin/revival-supervise resume
            /usr/sbin/revival-supervise status | grep -Fx mode=normal
            grep -q '"state":"absent"' /run/revival-storage-health/status.json
        fi
        marker=/var/lib/revival-state/release-qemu-marker
        if [ "$1" = absent ]; then
            test ! -e "$marker"
            printf 'persistent\n' > "$marker"
            logger -t revival-release-test "selected-log-marker"
            sleep 1
            /usr/sbin/revival-log-snapshot --persist
            sync
        else
            test "$(cat "$marker")" = persistent
        fi
        grep -q selected-log-marker /var/lib/revival-state/log/latest
        printf 'REVIVAL_RELEASE_READY\n'
    """
    return subprocess.run(
        ssh + ["sh -s -- " + expected_marker + (" stable" if stable else "")], input=command, text=True,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=15,
    )


def boot_and_probe(args, disk, logs, name, marker):
    port = free_local_port()
    ssh = [
        "ssh", "-F", "/dev/null", "-o", "BatchMode=yes", "-o", "ConnectTimeout=2",
        "-o", "StrictHostKeyChecking=yes", "-o", f"UserKnownHostsFile={args.known_hosts}",
        "-o", f"HostKeyAlias={args.host_alias}", "-i", str(args.admin_key),
        "-p", str(port), "root@127.0.0.1",
    ]
    command = [
        str(args.qemu), "-L", str(args.qemu_data), "-M", "versatilepb", "-cpu", "arm926",
        "-m", "256", "-display", "none", "-monitor", "none", "-audio", "none",
        "-nographic", "-no-reboot", "-kernel", str(args.kernel), "-dtb", str(args.dtb),
        "-drive", f"file={disk},if=scsi,format=raw",
        "-append", "console=ttyAMA0,115200 root=/dev/sda1 rootwait ro rootflags=noload panic=-1",
        "-netdev", f"user,id=lab,restrict=on,hostfwd=tcp:127.0.0.1:{port}-:2222",
        "-device", "rtl8139,netdev=lab,romfile=",
    ]
    with (logs / (name + ".serial")).open("wb") as serial:
        with subprocess.Popen(command, stdout=serial, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL) as vm:
            try:
                deadline = time.monotonic() + 90
                while time.monotonic() < deadline:
                    if vm.poll() is not None:
                        raise RuntimeError("QEMU exited before boot")
                    ready = subprocess.run(ssh + ["true"], capture_output=True, text=True, timeout=6)
                    if ready.returncode == 0:
                        break
                    if "Host key verification failed" in ready.stderr:
                        raise RuntimeError(ready.stderr)
                    time.sleep(1)
                else:
                    raise RuntimeError("SSH did not come up on the test VM")
                result = check_guest(ssh, marker, args.stable)
                (logs / (name + ".checks")).write_text(result.stdout + result.stderr)
                result.check_returncode()
                if "REVIVAL_RELEASE_READY" not in result.stdout:
                    raise RuntimeError("Guest checks did not complete")
                sftp = ["sftp", "-q", "-b", "-", *ssh[1:-3], "-P", *ssh[-2:]]
                download = disk.parent / "sftp-check"
                subprocess.run(
                    sftp, input=f'get /var/lib/revival-state/release-qemu-marker "{download}"\n',
                    text=True, check=True, timeout=12,
                )
                if download.read_bytes() != b"persistent\n":
                    raise ValueError("SFTP did not preserve the state marker")
                download.unlink()
                subprocess.run(ssh + ["sync; poweroff"], capture_output=True, timeout=8)
                try:
                    vm.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    output = (logs / (name + ".serial")).read_bytes()
                    if b"Power down" not in output and b"System halted instead" not in output:
                        raise RuntimeError("Guest did not reach the kernel power-down path")
            finally:
                if vm.poll() is None:
                    vm.terminate()
                    vm.wait(timeout=5)
    print(f"PASS {name}: pinned SSH, root, state and service guard", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for path in ("root", "state", "qemu", "qemu-data", "kernel", "dtb", "admin-key", "known-hosts", "logs"):
        parser.add_argument("--" + path, type=lambda value: Path(value).resolve(), required=True)
    parser.add_argument("--host-alias", required=True)
    parser.add_argument("--stable", action="store_true", help="check the Stable supervision and storage cache")
    args = parser.parse_args()
    os.umask(0o077)
    args.logs.mkdir()
    with tempfile.TemporaryDirectory(dir=args.logs) as tmp:
        disk = Path(tmp, "candidate.raw")
        make_disk(args.root, args.state, disk)
        boot_and_probe(args, disk, args.logs, "first", "absent")
        check_root(args.root, disk)
        boot_and_probe(args, disk, args.logs, "second", "present")
        check_root(args.root, disk)


if __name__ == "__main__":
    main()
