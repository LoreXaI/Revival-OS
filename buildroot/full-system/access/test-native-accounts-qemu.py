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
    if getattr(args, "cc", None) and not getattr(args, "saturated_groups", False):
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
    if getattr(args, "private_areas", False) and not args.separate_test_volume:
        # Only thermal readiness is synthetic. Preserve the real storage
        # coordinator, member count, mount, mode, owner and service locks.
        thermal = work / "fixture-thermal"
        thermal.write_text('#!/bin/sh\n[ "$1" = ready ]\n')
        files.append((thermal, "/usr/sbin/revival-thermal"))
        assert (args.overlay / "usr/sbin/test-private-identity").is_file()
        assert (args.overlay / "usr/sbin/revival-raid-read-write").is_file()
        assert "_rvprivate:x:457:" in (args.overlay / "etc/group").read_text().splitlines()
    if getattr(args, "separate_test_volume", False):
        for op in ("mkdir /srv/revival/private", "sif /srv/revival/private mode 040700"):
            subprocess.run(["debugfs", "-w", "-R", op, root], check=True, capture_output=True)
    for item, target in files:
        mode = "0644" if target == "/etc/group" else "0755"
        for op in (f"rm {target}", f"write {item} {target}", f"sif {target} uid 0",
                   f"sif {target} gid 0", f"sif {target} mode 010{mode}"):
            subprocess.run(["debugfs", "-w", "-R", op, root], check=True, capture_output=True)
        value = subprocess.check_output(["debugfs", "-R", f"stat {target}", root], stderr=subprocess.DEVNULL)
        assert b"Type: regular" in value and f"Mode:  {mode}".encode() in value, target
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


def saturated_groups(args, disk, dtb, log):
    """Reopen a legacy registry at its historical limit on a private state disk."""
    access = "/usr/sbin/revival-access"
    active = [{"name": "revival-admin", "gid": 3100, "members": ["admin"]},
              {"name": "archive", "gid": 3101, "members": ["alice"]}]
    rules = [{"name": "archive", "gid": 3101, "permission": "read"}]
    new_root = disk.with_name("root.ext4")
    release = runpy.run_path(str(HERE.parent / "test-release-qemu.py"))

    def switch(root):
        # Replace only p1 of the disposable test disk. Boot the other root
        # against exactly the same state, without migrating the test data.
        assert root.stat().st_size == 128 * 1024**2
        subprocess.run(["dd", f"if={root}", f"of={disk}", "bs=1M", "seek=1",
                        "conv=notrunc", "status=none"], check=True)
        release["check_root"](root, disk)

    def fingerprint(guest, relative):
        text = shell(guest, f"sha256sum {STATE}/{relative}")
        return next(line.split()[0] for line in text.splitlines() if line.endswith("/" + relative))

    def shares(guest, update=None):
        if update is None:
            command = f"{access} shares-get"
        else:
            request = {"shares": [], "primary_groups": update, "revision": shares(guest)["revision"]}
            command = f"printf '%s' {shlex.quote(json.dumps(request))} | {access} shares-set"
        output = shell(guest, command)
        return json.loads(next(line for line in output.splitlines() if line.startswith("{")))

    def reboot(guest):
        shell(guest, f"sync && umount {STATE}")
        guest.sendline("reboot -f")
        guest.expect(pexpect.EOF, timeout=15)

    switch(args.legacy_root)
    first = start_guest(args, disk, dtb, log)
    try:
        valid_boot(first)
        shell(first, f"{ACCOUNTS} --initial-web-admin")
        change(first, "account-create", name="alice")
        change(first, "group-create", name="archive")
        change(first, "group-members", name="archive", members=["alice"])
        users = observed(first)["users"]
        shell(first, f"umask 077; mkdir -p {STATE}/samba")
        assert shares(first, rules)["primary_groups"] == rules
        # Seed the old on-disk format before a cold boot. Only this fixture
        # step writes the registry directly, never the post-upgrade changes.
        shell(first, "i=3102 && while [ $i -le 3115 ]; do "
              f"echo old$i:!:$i: >>{STATE}/accounts/group || break; i=$((i+1)); done; test $i = 3116")
        baseline = fingerprint(first, "accounts/group")
        reboot(first)
    finally:
        first.close(force=True)

    switch(new_root)
    second = start_guest(args, disk, dtb, log)
    try:
        valid_boot(second)
        original = observed(second)
        assert original["groups"] == active and original["users"] == users and original["published"]
        assert shares(second)["primary_groups"] == rules
        shell(second, f"test $(wc -l <{STATE}/accounts/group) = 16 && ! grep '^old' /etc/group")
        change(second, "group-create", name="fresh")
        change(second, "group-members", name="fresh", members=["alice"])
        extra = {"name": "fresh", "gid": 3116}
        assert observed(second)["groups"] == active + [{**extra, "members": ["alice"]}]
        shell(second, "grep -qx 'fresh:x:3116:alice' /etc/group && id -Gn alice | grep -qw fresh")
        extended = rules + [{**extra, "permission": "write"}]
        assert shares(second, extended)["primary_groups"] == extended
        assert shares(second, rules)["primary_groups"] == rules
        change(second, "group-remove", name="fresh")
        state = observed(second)
        assert state["groups"] == active and state["users"] == users and state["published"]
        assert fingerprint(second, "accounts/group") == baseline
        shell(second, f"! grep '^fresh:' /etc/group && grep -qx '3116:fresh' {STATE}/group-ids")
        reservations = fingerprint(second, "group-ids")
        reboot(second)
        print("PASS 2 live + 14 retired groups, GID 3116 publication, share policy and removal")
    finally:
        second.close(force=True)

    switch(args.legacy_root)
    legacy = start_guest(args, disk, dtb, log)
    try:
        valid_boot(legacy)
        projection = observed(legacy)
        assert projection["groups"] == active and projection["users"] == users and projection["published"]
        assert fingerprint(legacy, "accounts/group") == baseline and shares(legacy)["primary_groups"] == rules
        shell(legacy, f"{ACCOUNTS} --published-admin && "
              "id -Gn admin | grep -qw revival-admin && id -Gn alice | grep -qw archive")
        assert change(legacy, "group-create", name="testfull", expected=3)["error"] == "group_limit"
        # A legacy account change replaces accounts/ as a unit.
        change(legacy, "account-create", name="bob")
        change(legacy, "account-remove", name="bob")
        projected = observed(legacy)
        assert projected["users"] == users and projected["groups"] == active
        assert projected["revision"] != state["revision"] and projected["published"]
        assert fingerprint(legacy, "accounts/group") == baseline
        assert fingerprint(legacy, "group-ids") == reservations
        reboot(legacy)
        print("PASS original p1 still publishes the same users, groups and primary grant after retirement")
    finally:
        legacy.close(force=True)

    switch(new_root)
    third = start_guest(args, disk, dtb, log)
    try:
        valid_boot(third)
        assert observed(third) == projected
        for name in ("fresh", "old3115"):
            assert change(third, "group-create", name=name, expected=3)["error"] == "identity_conflict"
        assert change(third, "group-members", name="revival-admin", members=[], expected=3)["error"] == "last_admin"
        assert published(third) == projected["revision"]
        change(third, "group-create", name="another")
        after = observed(third)
        assert after["groups"] == active + [{"name": "another", "gid": 3117, "members": []}]
        assert after["users"] == users and after["published"]
        assert shares(third)["primary_groups"] == rules
        shell(third, f"{ACCOUNTS} --published-admin && grep -qx '3116:fresh' {STATE}/group-ids && "
              f"grep -qx '3117:another' {STATE}/group-ids && "
              "grep -qx 'another:x:3117:' /etc/group && ! grep '^fresh:' /etc/group && "
              "id -Gn admin | grep -qw revival-admin && id -Gn alice | grep -qw archive")
        reboot(third)
        print("PASS restart preserves users, last administrator and policy, GID 3117 allocated without reuse")
    finally:
        third.close(force=True)


def saturated_users(args, disk, dtb, log):
    """Same synthetic p2 across legacy, extended, rollback and restart."""
    patched = disk.with_name("root.ext4")
    release = runpy.run_path(str(HERE.parent / "test-release-qemu.py"))

    def boot(root):
        assert root.stat().st_size == 128 * 1024**2
        subprocess.run(["dd", f"if={root}", f"of={disk}", "bs=1M", "seek=1",
                        "conv=notrunc", "status=none"], check=True)
        release["check_root"](root, disk)
        g = start_guest(args, disk, dtb, log)
        valid_boot(g)
        return g

    def stop(g):
        shell(g, f"sync && umount {STATE}")
        g.sendline("reboot -f")
        g.expect(pexpect.EOF, timeout=15)

    def rejected(g, name, reason):
        assert change(g, "account-create", name=name, expected=3)["error"] == reason

    g = boot(args.legacy_root)
    try:
        shell(g, f"{ACCOUNTS} --initial-web-admin")
        # Populate only this disposable disk with three locked and 28 retired
        # records. Do not fabricate the administrator or any credentials.
        shell(g, f"cd {STATE}/accounts && i=3001; while test $i -lt 3032; do "
              "echo old$i:x:$i:65534:Revival account:/:/bin/false >>passwd || break; "
              "h='!!'; test $i -ge 3004 || h='!'; "
              "echo old$i:$h:1:0:99999:7::: >>shadow || break; i=$((i+1)); done; "
              f"cd / && test $i = 3032 && {ACCOUNTS} boot")
        old = observed(g)
        assert len(old["users"]) == 4 and old["published"]
        rejected(g, "fresh", "account_limit")
        print("PASS old root reproduces account_limit with 4 active and 28 retired")
        stop(g)
    finally:
        g.close(force=True)

    g = boot(patched)
    try:
        assert observed(g) == old
        rejected(g, "old3031", "identity_conflict")
        change(g, "account-create", name="fresh")
        change(g, "account-password", name="fresh", password=secrets.token_urlsafe(18), secret=True)
        change(g, "group-create", name="readers")
        change(g, "group-members", name="readers", members=["fresh", "old3001"])
        assert change(g, "account-remove", name="admin", expected=3)["error"] == "last_admin"
        state = observed(g)
        assert state["users"][:-1] == old["users"] and state["users"][-1]["uid"] == 3032
        assert state["users"][-1]["password_configured"] and published(g) == state["revision"]
        shell(g, f"test $(id -u fresh) = 3032 && id -Gn fresh | grep -qw readers && "
              f"grep -qx '3032:fresh' {STATE}/user-ids && {ACCOUNTS} --published-admin")
        print("PASS UID 3032, old identities, password, group membership and last admin")
        stop(g)
    finally:
        g.close(force=True)

    g = boot(patched)
    try:
        assert observed(g) == state
        shell(g, f"cd {STATE} && mv user-ids saved && ! {ACCOUNTS} get && "
              f"umask 077 && printf 'v1:1\\n3032:wrong\\n' >user-ids && ! {ACCOUNTS} get && "
              f"mv saved user-ids && cd / && {ACCOUNTS} --published-admin")
        change(g, "account-remove", name="fresh")
        rejected(g, "fresh", "identity_conflict")
        assert observed(g)["users"] == old["users"]
        shell(g, f"! id fresh && {ACCOUNTS} --reserved fresh && "
              "grep -qx 'readers:x:3101:old3001' /etc/group")
        print("PASS reboot, missing/mismatched ledger refused, removal and reservation")
        stop(g)
    finally:
        g.close(force=True)

    g = boot(args.legacy_root)
    try:
        assert observed(g)["users"] == old["users"]
        shell(g, f"{ACCOUNTS} --published-admin")
        change(g, "group-create", name="extra")
        rejected(g, "fresh", "account_limit")
        print("PASS legacy after retirement can still write groups and publish admin")
        stop(g)
    finally:
        g.close(force=True)

    g = boot(patched)
    try:
        rejected(g, "fresh", "identity_conflict")
        change(g, "account-create", name="later")
        shell(g, f"test $(id -u later) = 3033 && ! id fresh && {ACCOUNTS} --published-admin")
        assert observed(g)["users"][:-1] == old["users"]
        print("PASS extended root after rollback allocates UID 3033, never reuses 3032")
        stop(g)
    finally:
        g.close(force=True)


def test(args, work):
    base = digest(args.disk)
    disk = stage(args, work)
    tree = subprocess.check_output([args.dtc, "-q", "-I", "dtb", "-O", "dts", args.dtb], text=True)
    assert "rng-seed" not in tree
    dtb = work / "seeded.dtb"
    tree = tree.replace("\tchosen {", f"\tchosen {{\n\t\trng-seed = [{os.urandom(64).hex(' ')}];")
    subprocess.run([args.dtc, "-q", "-I", "dts", "-O", "dtb", "-o", dtb, "-"], input=tree, text=True, check=True)
    with args.log.open("w") as log:
        if args.saturated_groups or args.saturated_users:
            probe = saturated_groups if args.saturated_groups else saturated_users
            probe(args, disk, dtb, log)
            assert digest(args.disk) == base
            return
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
    limit = parser.add_mutually_exclusive_group()
    limit.add_argument("--saturated-users", action="store_true", help="exercise the legacy 32-row boundary")
    limit.add_argument("--saturated-groups", action="store_true", help="exercise the legacy 16-row boundary")
    parser.add_argument("--legacy-root", type=Path, help="128 MiB p1 for the rollback test")
    args = parser.parse_args()
    if (args.saturated_groups or args.saturated_users) != bool(args.legacy_root):
        parser.error("saturation tests require --legacy-root and vice versa")
    with tempfile.TemporaryDirectory(prefix="revival-native-accounts-") as temporary:
        test(args, Path(temporary))
