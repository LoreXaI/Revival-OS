#!/usr/bin/env python3
"""Exercise persistent POSIX identities on a disposable ARM Buildroot disk."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import runpy
import secrets
import shlex
import subprocess
import tempfile

import pexpect

HERE = Path(__file__).resolve().parent
FIXTURE = runpy.run_path(str(HERE.parents[1] / "phase5/test-services-qemu.py"))
shell = FIXTURE["shell"]
ACCOUNTS = "/usr/sbin/revival-accounts"
STATE = "/var/lib/revival-state"


def digest(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def stage(args, work):
    root, disk = work / "root.ext4", work / "disk.raw"
    for original, copy in ((args.root, root), (args.disk, disk)):
        subprocess.run(["cp", "--reflink=auto", "--sparse=always", original, copy], check=True)
    files = [(item, "/" + item.relative_to(args.overlay).as_posix())
             for item in args.overlay.rglob("*") if item.is_file()]
    if getattr(args, "cc", None):
        probe = work / "namespace-probe"
        source = """
#define _GNU_SOURCE
#include <sched.h>
#include <unistd.h>
int main(int argc, char **argv) {
    if (argc < 2 || unshare(CLONE_NEWNS) < 0) return 90;
    execv(argv[1], argv + 1);
    return 91;
}
"""
        subprocess.run([args.cc, "-x", "c", "-", "-o", probe], input=source, text=True, check=True)
        files.append((probe, "/usr/sbin/revival-test-mount-namespace"))
    for item, target in files:
        for op in (f"rm {target}", f"write {item} {target}", f"sif {target} uid 0",
                   f"sif {target} gid 0", f"sif {target} mode 0100755"):
            subprocess.run(["debugfs", "-w", "-R", op, root], check=True, capture_output=True)
        value = subprocess.check_output(["debugfs", "-R", f"stat {target}", root], stderr=subprocess.DEVNULL)
        assert b"Type: regular" in value and b"Mode:  0755" in value, target
    subprocess.run(["dd", f"if={root}", f"of={disk}", "bs=1M", "seek=1", "conv=notrunc", "status=none"],
                   check=True)
    return disk


def body(guest, action, data, expected=0, secret=False):
    capture = guest.logfile_read
    if secret:
        guest.logfile_read = None
    try:
        request = shlex.quote(json.dumps(data))
        output = shell(guest, f"printf '%s' {request} | {ACCOUNTS} {action} >/run/reply; "
                       f"rc=$?; cat /run/reply; test \"$rc\" = {expected}",
                       password=data.get("password") if secret else None)
        result = json.loads(next(line for line in output.splitlines() if line.startswith("{")))
    finally:
        guest.logfile_read = capture
    if secret:
        assert data["password"] not in json.dumps(result)
    return result


def observed(guest):
    output = shell(guest, f"{ACCOUNTS} get")
    return json.loads(next(line for line in output.splitlines() if line.startswith("{")))


def published(guest):
    response = shell(guest, f"{ACCOUNTS} --published")
    revision = next(row.strip() for row in response.splitlines()
                    if len(row.strip()) == 64 and all(c in "0123456789abcdef" for c in row.strip()))
    assert revision == observed(guest)["revision"], response
    return revision


def change(guest, action, *, expected=0, secret=False, **data):
    return body(guest, action, {**data, "revision": observed(guest)["revision"]}, expected, secret)


def valid_boot(guest):
    guest.expect(r"# $")
    shell(guest, "mount -t proc proc /proc && mount -t sysfs sysfs /sys && mount -t tmpfs tmpfs /run && "
          "for file in passwd group shadow; do cp /etc/$file /run/base-$file; done")
    shell(guest, f"test \"$(id -u root)\" = 0 && ! {ACCOUNTS} get && /usr/sbin/revival-state start && "
          "/etc/init.d/S36revival-accounts start && /usr/sbin/revival-state require")


def start_guest(args, disk, dtb, log):
    command = [
        "-M", "versatilepb", "-cpu", "arm926", "-m", "256", "-nographic", "-no-reboot",
        "-audio", "none", "-monitor", "none", "-kernel", str(args.kernel), "-dtb", str(dtb),
        "-drive", f"file={disk},if=scsi,format=raw",
        "-append", "console=ttyAMA0,115200 root=/dev/sda1 rootwait ro rootflags=noload init=/bin/sh panic=-1",
        "-nic", "none",
    ]
    guest = pexpect.spawn(str(args.qemu), command, timeout=55, encoding="utf-8", codec_errors="replace")
    guest.logfile_read = log
    return guest


def test(args, work):
    base = digest(args.disk)
    disk = stage(args, work)
    tree = subprocess.check_output([args.dtc, "-q", "-I", "dtb", "-O", "dts", args.dtb], text=True)
    assert "rng-seed" not in tree
    dtb = work / "seeded.dtb"
    tree = tree.replace("\tchosen {", f"\tchosen {{\n\t\trng-seed = [{os.urandom(64).hex(' ')}];")
    subprocess.run([args.dtc, "-q", "-I", "dts", "-O", "dtb", "-o", dtb, "-"], input=tree, text=True, check=True)
    with args.log.open("w") as log:
        first = start_guest(args, disk, dtb, log)
        try:
            valid_boot(first)
            init = observed(first)
            assert init["users"] == [] and init["groups"] == [{"name": "revival-admin", "gid": 3100, "members": []}]
            shell(first, f"test ! -e {STATE}/accounts && ! grep -q '^revival-admin:' /etc/group && "
                  f"! {ACCOUNTS} --published")
            change(first, "account-create", name="root", expected=2)
            change(first, "account-create", name="revival-admin", expected=3)
            shell(first, f"test ! -e {STATE}/samba/private/passdb.tdb && "
                  f"(umask 077; mkdir -p {STATE}/samba/private) && touch {STATE}/samba/private/passdb.tdb && "
                  f"! {ACCOUNTS} --initial-web-admin && test ! -e {STATE}/accounts && "
                  f"rm {STATE}/samba/private/passdb.tdb && {ACCOUNTS} --initial-web-admin && "
                  f"! {ACCOUNTS} --initial-web-admin && test \"$(id -u admin)\" = 3000 && "
                  "id -Gn admin | grep -qw revival-admin && "
                  "awk -F: '$1==\"admin\" && $3==1 {yes=1} END {exit !yes}' /etc/shadow")
            published(first)
            change(first, "account-create", name="alice")
            body(first, "account-create", {"name": "bob", "revision": init["revision"]}, expected=3)
            shell(first, "test \"$(id -u alice)\" = 3001 && test \"$(id -g alice)\" = 65534 && "
                  "grep -qx 'alice:x:3001:65534:Revival account:/:/bin/false' /etc/passwd && "
                  "grep -qx 'alice:!:1:0:99999:7:::' /etc/shadow && "
                  "grep -qx 'revival-admin:x:3100:admin' /etc/group")
            before = change(first, "group-create", name="media")["revision"]
            change(first, "group-members", name="media", members=["alice"])
            change(first, "group-members", name="media", members=[])
            body(first, "group-members", {"name": "media", "members": ["alice"], "revision": before}, expected=3)
            change(first, "group-members", name="media", members=["alice"])
            shell(first, "id -Gn alice | grep -qw media && test \"$(id -u root)\" = 0 && "
                  "printf 'test payload\n' >/run/media-proof && chgrp media /run/media-proof && "
                  "chmod 0640 /run/media-proof && "
                  "su -s /bin/sh -c 'test -r /run/media-proof && ! test -w /run/media-proof' alice")
            change(first, "account-password", name="alice", password=secrets.token_urlsafe(18), secret=True)
            previous = published(first)
            change(first, "group-members", name="revival-admin", members=["alice"])
            assert published(first) != previous
            shell(first, "! id -Gn admin | grep -qw revival-admin")
            change(first, "account-remove", name="admin")
            change(first, "group-members", name="revival-admin", members=[], expected=3)
            change(first, "account-lock", name="alice", expected=3)
            change(first, "account-remove", name="alice", expected=3)
            change(first, "account-create", name="bob")
            shell(first, "su -s /bin/sh -c '! test -r /run/media-proof' bob")
            change(first, "account-password", name="bob", password=secrets.token_urlsafe(18), secret=True)
            change(first, "group-members", name="revival-admin", members=["alice", "bob"])
            change(first, "account-lock", name="alice")
            state = observed(first)
            alice, bob = state["users"]
            assert (alice["uid"], alice["password_configured"]) == (3001, False)
            assert (bob["uid"], bob["password_configured"]) == (3002, True)
            shell(first, "id -Gn bob | grep -qw revival-admin && "
                  "awk '$5==\"/etc/passwd\" || $5==\"/etc/group\" || $5==\"/etc/shadow\" "
                  "{if ($6~/^ro(,|$)/) count++} END {exit count!=3}' /proc/self/mountinfo && "
                  "for file in passwd group shadow; do diff -u /run/base-$file /etc/$file | grep -q '^+'; done && "
                  f"ls -ldn /etc/shadow {STATE}/accounts/shadow | "
                  "awk '$1==\"-rw-------\" && $3==0 && $4==0 {count++} END {exit count!=2}'")
            old = published(first)
            if args.cc:
                shell(first, f"revival-test-mount-namespace {ACCOUNTS} boot >/run/refused; "
                      "rc=$?; test \"$rc\" = 4 && grep -q initial_mount_namespace_required /run/refused")
                assert published(first) == old
            shell(first, f"flock -n {STATE} /bin/sh -c '! {ACCOUNTS} boot' && "
                  f"flock -sn /run/revival-accounts/publish.lock {ACCOUNTS} --published")
            assert published(first) == old
            shell(first, "cp /etc/shadow /run/pre-change-shadow && mount --bind /run/base-passwd /etc/passwd")
            result = change(first, "account-password", name="bob", password=secrets.token_urlsafe(18),
                            secret=True, expected=4)
            assert result["error"] == "native_projection_failed_restart_required"
            assert observed(first)["revision"] != old
            shell(first, f"! cmp -s /run/pre-change-shadow /etc/shadow && "
                  f"! {ACCOUNTS} --published && test ! -e /run/revival-accounts/published && "
                  "umount /etc/passwd")
            shell(first, f"! {ACCOUNTS} --published && {ACCOUNTS} boot")
            repaired = published(first)
            assert repaired != old
            shell(first, "printf 'rogue:x:3999:\n' >>/run/revival-accounts/group")
            shell(first, f"! {ACCOUNTS} --published && {ACCOUNTS} boot")
            assert published(first) == repaired
            state = observed(first)
            shell(first, f"sync && umount {STATE}")
            first.sendline("reboot -f")
            first.expect(pexpect.EOF, timeout=15)
            print("PASS publication receipt, failed projection, drift, lock contention, bootstrap and revision revocation")
        finally:
            first.close(force=True)

        second = start_guest(args, disk, dtb, log)
        try:
            valid_boot(second)
            assert observed(second) == state
            assert published(second) == state["revision"]
            shell(second, "test \"$(id -u alice)\" = 3001 && id -Gn bob | grep -qw revival-admin && "
                  "grep -qx 'alice:!:1:0:99999:7:::' /etc/shadow && test \"$(id -u root)\" = 0")
            change(second, "account-remove", name="alice")
            shell(second, "! id alice && grep -qx 'media:x:3101:' /etc/group")
            change(second, "account-create", name="alice", expected=3)
            change(second, "account-create", name="charlie")
            change(second, "group-remove", name="revival-admin", expected=2)
            change(second, "group-remove", name="media")
            change(second, "group-create", name="media", expected=3)
            change(second, "group-create", name="archive")
            shell(second, "test \"$(id -u charlie)\" = 3003 && id -Gn bob | grep -qw revival-admin && "
                  "! grep -q '^media:' /etc/group && grep -qx 'archive:x:3102:' /etc/group")
            print("PASS restart restores effective native files; retired UID held and technical accounts retained")
        finally:
            second.close(force=True)
    assert digest(args.disk) == base


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("qemu", "kernel", "dtb", "dtc", "root", "disk", "overlay", "log"):
        parser.add_argument(f"--{option}", required=True, type=lambda p: Path(p).absolute())
    parser.add_argument("--cc", type=lambda p: Path(p).absolute(), required=True)
    with tempfile.TemporaryDirectory(prefix="revival-native-accounts-") as temporary:
        test(parser.parse_args(), Path(temporary))
