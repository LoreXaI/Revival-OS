#!/usr/bin/env python3
"""Exercise the actual aMule binaries and confinement in an ARM926 guest."""
import argparse
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import tempfile

import pexpect


HERE = Path(__file__).resolve().parent
BUILDROOT = HERE.parents[1] / "buildroot"
RELEASE = runpy.run_path(str(BUILDROOT / "full-system/test-release-qemu.py"))
SHELL = runpy.run_path(str(BUILDROOT / "phase5/test-services-qemu.py"))["shell"]
STATE = "/var/lib/revival-state"
SERVICE = "/usr/sbin/revival-amule"
RAID = "/usr/sbin/revival-raid-read-write"
LOCK = "/run/revival-amule.service.lock"
RUNTIME = "/run/revival-amule"
JAIL_DATA = f"{RUNTIME}/jail/storage"
DATA = "/srv/revival/data/amule"
GATE = "/run/revival-storage-protection"
PUBLISH_GATE = "/fixture/publish-storage-gate"


def debugfs(image, command):
    return subprocess.check_output(["debugfs", "-R", command, image], text=True,
                                   stderr=subprocess.DEVNULL)


def stage(args, work):
    image = work / "root.ext4"
    shutil.copyfile(args.root, image)
    overlay = work / "overlay"
    (overlay / "etc").mkdir(parents=True)
    for name in ("passwd", "group", "shadow"):
        debugfs(image, f"dump /etc/{name} {overlay / 'etc' / name}")
    subprocess.run(["sh", HERE / "install-amule-runtime.sh", overlay, args.cc], check=True)
    shutil.copytree(args.payload, overlay / "fixture/payload")
    (overlay / "fixture/payload/.version").write_text("3.2.0\n")
    listener = work / "occupy-api.c"
    listener.write_text("""
#define _GNU_SOURCE
#define _FILE_OFFSET_BITS 64
#include "completed-file.h"
#include <arpa/inet.h>
#include <fcntl.h>
#include <grp.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/xattr.h>
#include <unistd.h>

int main(int argc, char **argv)
{
    if (argc == 2 && !strcmp(argv[1], "storage-isolation")) {
        if (chroot("/run/revival-amule/jail") || chdir("/") || setgroups(0, NULL) ||
                setgid(454) || setuid(454))
            return 1;
        if (open("/storage/.revival-amule-id", O_RDONLY) >= 0 ||
                open("/storage/.revival-amule-id", O_WRONLY) >= 0 ||
                open("/storage/unpublished/probe", O_RDONLY) >= 0 ||
                open("/storage/.revival-media-transfer", O_RDONLY | O_DIRECTORY) >= 0 ||
                open("/storage/sibling-created", O_WRONLY | O_CREAT | O_EXCL, 0600) >= 0)
            return 1;
        return 0;
    }
    if (argc == 3 && !strcmp(argv[1], "completed-receipt")) {
        int fd = open(argv[2], O_RDONLY | O_NOFOLLOW);
        const char *name = strrchr(argv[2], '/');
        struct stat st;
        return fd < 0 || !name || fstat(fd, &st) || !completed_marked(fd, name + 1, &st);
    }
    if (argc == 2 || argc == 3) {
        /* Access ACL with read/traverse permission for UID 455. */
        const unsigned char acl[] = {
            2, 0, 0, 0,
            1, 0, 7, 0, 255, 255, 255, 255,
            2, 0, 5, 0, 199, 1, 0, 0,
            4, 0, 0, 0, 255, 255, 255, 255,
            16, 0, 5, 0, 255, 255, 255, 255,
            32, 0, 0, 0, 255, 255, 255, 255
        };
        const char *path = argv[argc - 1];
        if (argc == 3 && !strcmp(argv[1], "acl-clear-default"))
            return removexattr(path, "system.posix_acl_default") != 0;
        if (argc == 3 && !strcmp(argv[1], "acl-present")) {
            unsigned char actual[sizeof(acl)];
            return getxattr(path, "system.posix_acl_access", actual, sizeof(actual)) != (ssize_t)sizeof(acl) ||
                   memcmp(actual, acl, sizeof(acl));
        }
        return setxattr(path, argc == 3 ? "system.posix_acl_default" : "system.posix_acl_access",
                        acl, sizeof(acl), 0) != 0;
    }
    int fd = socket(AF_INET, SOCK_STREAM, 0);
    struct sockaddr_in local = {
        .sin_family = AF_INET, .sin_port = htons(14713), .sin_addr.s_addr = htonl(INADDR_LOOPBACK)
    };
    if (fd < 0 || bind(fd, (struct sockaddr *)&local, sizeof(local)) || listen(fd, 1))
        return 1;
    for (;;)
        pause();
}
""")
    subprocess.run([args.cc, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", "-I", HERE, listener,
                    "-o", overlay / "fixture/occupy-api"], check=True)
    for name, script in {
        "usr/sbin/revival-thermal": '#!/bin/sh\n[ "$#:$1" = 1:ready ] && [ ! -e /run/thermal-not-ready ]\n',
        "usr/sbin/revival-apps": '#!/bin/sh\nset -eu\n[ "$#:$1:$2" = 2:materialize:amule ]\n'
        'mkdir -p /run/revival-apps/amule\n'
        'cp -a /fixture/payload /run/revival-apps/amule/\n'
        'if [ -f /run/amule-materialize-gate ]; then\n'
        '    IFS= read -r mode </run/amule-materialize-gate\n'
        '    rm /run/amule-materialize-gate\n'
        '    case "$mode" in\n'
        f'        renew) {PUBLISH_GATE} 0 ;;\n'
        f'        revoke) {PUBLISH_GATE} 1 ;;\n'
        f'        transient-block) {PUBLISH_GATE} 1 && {PUBLISH_GATE} 0 ;;\n'
        '        *) exit 2 ;;\n'
        '    esac\n'
        'fi\n',
        PUBLISH_GATE.removeprefix("/"): f"""#!/bin/sh
set -eu
case "$#:$1" in 1:[01]) ;; *) exit 2 ;; esac
scope={GATE}
mkdir -p "$scope"
rev=0 last=0
if [ -f "$scope/gate-proof" ]; then
    read -r version rev ino sample p2p index check capacity shutdown last rest <"$scope/gate-proof"
fi
rev=$((rev + 1))
if [ "$1" = 1 ]; then last=$rev; fi
read -r uptime ignored </proc/uptime
sample=${{uptime%%.*}}
printf 'v1 %s %s 0 0 0 0\n' "$sample" "$1" >"$scope/.gate"
chmod 0644 "$scope/.gate"
ino=$(stat -c %i "$scope/.gate")
printf 'v1 %s %s %s %s 0 0 0 0 %s 0 0 0 0\n' "$rev" "$ino" "$sample" "$1" "$last" >"$scope/.proof"
chmod 0644 "$scope/.proof"
mv -f "$scope/.gate" "$scope/gate"
mv -f "$scope/.proof" "$scope/gate-proof"
""",
    }.items():
        path = overlay / name
        path.write_text(script)
        path.chmod(0o755)
    shutil.copy2(BUILDROOT / "full-system/revival-raid-read-write", overlay / RAID.removeprefix("/"))
    protection = overlay / "usr/lib/revival/storage-protection.sh"
    shutil.copy2(BUILDROOT / "full-system/storage-protection/storage-protection.sh", protection)
    commands = work / "overlay.debugfs"
    with commands.open("w") as batch:
        for path in sorted(overlay.rglob("*")):
            target = "/" + str(path.relative_to(overlay))
            exists = "Inode:" in debugfs(image, f"stat {target}")
            if path.is_dir() and not exists:
                batch.write(f"mkdir {target}\n")
            elif path.is_file():
                if exists:
                    batch.write(f"rm {target}\n")
                mode = 0o640 if path.name == "shadow" else path.stat().st_mode & 0o777
                batch.write(f"write {path} {target}\nset_inode_field {target} mode 0100{mode:03o}\n")
    result = subprocess.run(["debugfs", "-w", "-f", commands, image], check=True,
                            capture_output=True, text=True)
    if "Could not allocate" in result.stderr:
        raise RuntimeError(result.stderr)
    return image


def prepare_guest(guest, address="192.0.2.15", *, ed2k=False):
    SHELL(guest, "mount -t proc proc /proc && mount -t sysfs sysfs /sys && "
          "mount -t tmpfs -o mode=0755,nosuid,nodev tmpfs /run && ip link set lo up && "
          f"ip link set eth0 up && ip addr add {address}/24 dev eth0 && "
          f"printf 'eth0 {address} dhcp\\n' >/run/interface && chmod 0600 /run/interface && "
          "/usr/sbin/revival-state start")
    SHELL(guest, f"{SERVICE} boot && {SERVICE} status | grep -q 'not_installed' && "
          f"{SERVICE} settings | grep -q '\"autostart\":false'")
    SHELL(guest, f"umask 077; mkdir -p {STATE}/apps/registry {STATE}/apps/data/amule && "
          f"printf '{{\"current\":\"3.2.0\"}}\\n' >{STATE}/apps/registry/amule && "
          f"revivalctl config set amule.enabled true && revivalctl config set amule.ed2k {str(ed2k).lower()} && "
          "revivalctl config set amule.kad false && revivalctl config set amule.min_free_mib 128 && "
          '! revivalctl config set amule.udp_port 4665 && '
          "revision=$(revivalctl config get amule | sed -n 's/.*\"revision\":\"\\([0-9a-f]*\\)\".*/\\1/p') && "
          "test -n \"$revision\" && revivalctl config apply amule \"$revision\"")
    SHELL(guest, f"{PUBLISH_GATE} 0")


def prepare_raid(guest):
    SHELL(guest, "mdadm --create /dev/md0 --metadata=1.0 --level=1 --raid-devices=2 "
          "--assume-clean --run /dev/sdb /dev/sdc && mkfs.ext4 -q /dev/md0 && "
          "mount -o errors=remount-ro /dev/md0 /srv/revival/data && chmod 0777 /srv/revival/data")
    SHELL(guest, 'umask 077; array=$(mdadm --detail --export /dev/md0 | sed -n "s/^MD_UUID=//p") && '
          'fs=$(blkid /dev/md0 | cut -d \'"\' -f2) && '
          'sequence=$(cat /sys/class/block/md0/diskseq) && device=$(cat /sys/class/block/md0/dev) && '
          'mount_id=$(awk \'$5=="/srv/revival/data" {print $1}\' /proc/self/mountinfo) && '
          'printf "%s %s %s %s %s\\n" "$sequence" "$device" "$array" "$fs" "$mount_id" '
          f'>/run/revival-raid-write.owner && {RAID} status')


def verify_automatic_shutdown(guest):
    # Hold the real process through TERM so the automatic drain is observable.
    SHELL(guest, 'draining=$(pidof amuled) && kill -STOP "$draining" && touch /run/thermal-not-ready')
    SHELL(guest, f"for n in $(seq 1 12); do {SERVICE} summary | grep -Fq '\"reason\":\"stopping\"' && break; sleep 1; done; "
          f"status=$({SERVICE} summary) && echo \"$status\" | grep -Fq '\"running\":true' && "
          "echo \"$status\" | grep -Fq '\"reason\":\"stopping\"' && echo \"$status\" | grep -Fq '\"transition\":true' && "
          "echo \"$status\" | grep -Fq '\"api_ready\":false' && echo PASS_AUTOMATIC_DRAIN")
    SHELL(guest, f"! {SERVICE} start && {SERVICE} summary | grep -Fq '\"last_error\":\"thermal_unavailable\"' && "
          'kill -CONT "$draining"')
    SHELL(guest, f"for n in $(seq 1 12); do test ! -e /run/revival-amule/worker && break; sleep 1; done; "
          f"{SERVICE} summary | grep -Fq '\"payload_mounts\":\"unknown\"' && "
          "test ! -e /run/revival-amule/worker && ! pidof amuled amuleapi && unlink /run/thermal-not-ready")


def verify_gate_lifecycle(guest):
    marker = f"{GATE}/resume-amule"
    clean = (f"! pidof amuled amuleapi && test ! -e {RUNTIME}/worker && "
             f"test ! -e /run/revival-amule-gateway && ! grep -Fq '{RUNTIME}/jail' /proc/self/mountinfo")
    SHELL(guest, f"{PUBLISH_GATE} 0 && {clean}")
    for mode in ("revoke", "transient-block"):
        SHELL(guest, f"printf '%s\\n' {mode} >/run/amule-materialize-gate && "
              f"! {SERVICE} start && {SERVICE} summary | grep -Fq '\"last_error\":\"storage_protection_active\"' && "
              f"{clean} && {PUBLISH_GATE} 0")
    SHELL(guest, f"printf '%s\\n' renew >/run/amule-materialize-gate && {SERVICE} start && "
          f"{SERVICE} summary | grep -Fq '\"api_ready\":true' && pidof amuled && pidof amuleapi")
    SHELL(guest, f"{PUBLISH_GATE} 1 && {SERVICE} storage-pause && {clean} && test -f {marker}")
    SHELL(guest, f"{PUBLISH_GATE} 0 && {SERVICE} storage-resume && "
          f"{SERVICE} summary | grep -Fq '\"api_ready\":true' && test ! -e {marker}")
    SHELL(guest, f"{SERVICE} stop && {clean} && test ! -e {marker}")
    print("PASS aMule renewal during materialization, persistent and transient veto, protected pause/resume and cleanup")


def verify(guest):
    prepare_guest(guest)
    SHELL(guest, f"! {SERVICE} start && test ! -e /srv/revival/data/amule")
    prepare_raid(guest)
    SHELL(guest, f"touch /run/thermal-not-ready && {SERVICE} status | grep -Fq '\"reason\":\"thermal_unavailable\"' && "
          f"! {SERVICE} start && test ! -e /srv/revival/data/amule && unlink /run/thermal-not-ready")
    SHELL(guest, f"mkdir -m 0711 /srv/revival/data/amule && ! {SERVICE} start && "
          f"test ! -e {STATE}/apps/data/amule/raid.identity && "
          "test -z \"$(ls -A /srv/revival/data/amule)\" && rmdir /srv/revival/data/amule")
    SHELL(guest, 'device=$(cat /sys/class/block/md0/dev) && '
          'fs=$(blkid /dev/md0 | cut -d \'"\' -f2) && '
          'mount_id=$(awk \'$5=="/srv/revival/data" {print $1}\' /proc/self/mountinfo) && '
          '! /usr/libexec/revival/amule/storage incoming temp 128 "$device" "$fs" "$((mount_id + 1))" && '
          "test ! -e /srv/revival/data/amule")
    SHELL(guest, "/fixture/occupy-api & blocker=$!; "
          "for attempt in 1 2 3 4 5; do netstat -lnt | grep -q '127.0.0.1:14713' && break; sleep 1; done; "
          "netstat -lnt | grep -q '127.0.0.1:14713' || exit 1; "
          "(while kill -0 \"$blocker\"; do "
          "if test -e /run/revival-amule-gateway/password; then touch /run/amule-secret-published; fi; "
          "sleep 0.1; done) >/dev/null 2>&1 & observer=$!; "
          f"! {SERVICE} start && ! pidof amuled amuleapi && "
          f"test ! -e /run/revival-amule-gateway && ! grep -Fq '{RUNTIME}/jail' /proc/self/mountinfo; "
          "launch_result=$?; kill \"$observer\" \"$blocker\"; wait \"$observer\" 2>/dev/null; wait \"$blocker\" 2>/dev/null; "
          "test \"$launch_result\" = 0 && test ! -e /run/amule-secret-published")
    SHELL(guest, f"{SERVICE} start-web | grep -q '\"accepted\":true' && "
          f"for n in $(seq 1 25); do {SERVICE} status | grep -q '\"api_ready\":true' && break; sleep 1; done; "
          f"{SERVICE} status | grep -q '\"api_ready\":true' || (cat {RUNTIME}/start.log; exit 1)")
    SHELL(guest, f"{SERVICE} summary | grep -Fq '\"payload_mounts\":\"shared\"'")
    SHELL(guest, f"{SERVICE} status | "
          "grep -q '\"running\":true.*\"peer_ports\":{\"tcp\":4662,\"udp\":4672,\"server_udp\":4665' && "
          f"test -d /srv/revival/data/amule/incoming && test -d /srv/revival/data/amule/temp && "
          f"test /srv/revival/data/amule/incoming -ef {RUNTIME}/jail/storage/incoming && "
          f"test /srv/revival/data/amule/temp -ef {RUNTIME}/jail/storage/temp && "
          "test \"$(stat -c %a /srv/revival/data)\" = 777 && "
          f"grep -Fx '/storage/incoming' {STATE}/apps/data/amule/core/shareddir.dat && "
          f"test -z \"$(ls -A {STATE}/apps/data/amule/core/Temp)\" && "
          f"test -z \"$(ls -A {STATE}/apps/data/amule/core/Incoming)\"")
    SHELL(guest, "! umount /srv/revival/data && "
          f"test \"$(readlink /proc/$(cut -d ' ' -f1 {RUNTIME}/worker)/cwd)\" = /srv/revival/data")
    SHELL(guest, f"awk -v path={JAIL_DATA} "
          "'$5==path && $6~/,nosuid,nodev,noexec(,|$)/ {shared=1} "
          '$5==path "/incoming" || $5==path "/temp" {separate=1} END {exit !(shared && !separate)}\' '
          "/proc/self/mountinfo && /fixture/occupy-api storage-isolation && "
          f"printf 'aMule completion fixture\\n' >{DATA}/temp/completion-fixture && "
          f"inode=$(stat -c %i {DATA}/temp/completion-fixture) && "
          f"sha=$(sha256sum {DATA}/temp/completion-fixture | cut -d ' ' -f1) && "
          f"mv {JAIL_DATA}/temp/completion-fixture {JAIL_DATA}/incoming/completion-fixture && "
          f"test \"$(stat -c %i {DATA}/incoming/completion-fixture)\" = \"$inode\" && "
          f"test \"$(sha256sum {DATA}/incoming/completion-fixture | cut -d ' ' -f1)\" = \"$sha\" && "
          f"rm {DATA}/incoming/completion-fixture && echo 'PASS shared mount preserves inode and SHA-256'")
    SHELL(guest, "summary=$(revivalctl amule summary) && printf 'Summary %s\\n' \"$summary\" && "
          "printf '%s\\n' \"$summary\" | grep -Eq '\"running\":true.*\"peer_ports\":null.*\"generation\":\"[0-9]+:[0-9]+\"' && "
          f"test ! -e {RUNTIME}/peer-ports && "
          "generation=$(printf '%s\\n' \"$summary\" | sed -n 's/.*\"generation\":\"\\([0-9:]*\\)\".*/\\1/p') && "
          "ports=$(revivalctl amule ports) && printf 'Ports %s\\n' \"$ports\" && "
          "printf '%s\\n' \"$ports\" | grep -Fq \"\\\"generation\\\":\\\"$generation\\\"\" && "
          f"status=$({SERVICE} status) && ports_shape=$(printf '%s\\n' \"$status\" | sed -n 's/.*\"peer_ports\":\\({{[^}}]*}}\\).*/\\1/p') && "
          "test -n \"$ports_shape\" && printf '%s\\n' \"$ports\" | grep -Fq \"$ports_shape\" && "
          f"test \"$(stat -c %u:%a {RUNTIME}/peer-ports)\" = 0:600")
    SHELL(guest, "for mode in status summary; do "
          'read -r before ignored </proc/uptime; '
          f'for n in $(seq 1 5); do {SERVICE} "$mode" >/dev/null || exit 1; done; '
          'read -r after ignored </proc/uptime; '
          'awk -v start="$before" -v end="$after" -v mode="$mode" '
          '\'BEGIN {printf "aMule %s mean (ARM926, n=5): %.0f ms\\n", mode, (end - start) * 200}\'; done')
    SHELL(guest, 'for name in amuled amuleapi; do '
          'pid=$(pidof "$name") || exit 1; '
          'grep -Eq "^Uid:[[:space:]]+454([[:space:]]+454){3}$" /proc/$pid/status || exit 1; '
          f'test "$(readlink /proc/$pid/root)" = {RUNTIME}/jail || exit 1; done && '
          'netstat -lnt | grep "127.0.0.1:14712" && netstat -lnt | grep "127.0.0.1:14713" && '
          f'! flock -n {LOCK} true && ! {RAID} disable')
    SHELL(guest, 'original_core=$(pidof amuled) && test -n "$original_core"')
    for attempt in (1, 2):
        SHELL(guest, 'old_api=$(pidof amuleapi) && kill -KILL "$old_api"')
        if attempt == 2:
            SHELL(guest, 'cd /sys/class/block/md0/md && grep -Fx max sync_max && echo 2048 >sync_max && '
                  'echo check >sync_action && grep -Fx check sync_action && cd / && '
                  'sleep 10 && test "$(pidof amuled)" = "$original_core"')
        SHELL(guest, "for n in $(seq 1 30); do "
              f"status=$({SERVICE} summary); "
              "printf '%s\\n' \"$status\" | grep -q '\"running\":true' || exit 1; "
              'new_api=$(pidof amuleapi || :); '
              'test -n "$new_api" && test "$new_api" != "$old_api" && '
              "printf '%s\\n' \"$status\" | grep -q '\"api_ready\":true' && break; sleep 1; done; "
              'test -n "$new_api" && test "$new_api" != "$old_api" && test "$(pidof amuled)" = "$original_core" && '
              f"{SERVICE} status | grep -q '\"api_ready\":true.*\"last_error\":null' && "
              f'echo "API recovery {attempt}: old=$old_api new=$new_api core=$original_core"')
    SHELL(guest, 'cd /sys/class/block/md0/md && grep -Fx check sync_action && '
          f'{SERVICE} stop && ! {SERVICE} start && ! pidof amuled amuleapi && '
          'echo idle >sync_action && echo max >sync_max && cd / && '
          f'{SERVICE} start && {SERVICE} status | grep -q \'"api_ready":true\'')
    print("PASS running aMule and API recovery during a healthy MD check, strict cold start until idle")
    SHELL(guest, "mv /srv/revival/data/amule /srv/revival/data/amule-original && "
          "ln -s /tmp /srv/revival/data/amule && "
          f"test /srv/revival/data/amule-original/incoming -ef {RUNTIME}/jail/storage/incoming")
    SHELL(guest, f"{SERVICE} stop && ! pidof amuled amuleapi && "
          f"test ! -e /run/revival-amule-gateway && ! grep -Fq '{RUNTIME}/jail' /proc/self/mountinfo && "
          f"touch {STATE}/apps/data/amule/core/test-state")
    SHELL(guest, f"mv {STATE}/apps/data/amule/raid.identity {STATE}/apps/data/amule/raid.pending && "
          "unlink /srv/revival/data/amule-original/.revival-amule-id")
    SHELL(guest, f"! {SERVICE} start && test -L /srv/revival/data/amule && "
          "unlink /srv/revival/data/amule && "
          f"mkdir -m 0711 /srv/revival/data/amule && ! {SERVICE} start && "
          "test -z \"$(ls -A /srv/revival/data/amule)\" && "
          "rmdir /srv/revival/data/amule && mv /srv/revival/data/amule-original /srv/revival/data/amule")
    SHELL(guest, "mount --bind /srv/revival/data/amule/incoming /srv/revival/data/amule/incoming && "
          f"! {SERVICE} start && umount /srv/revival/data/amule/incoming && "
          "/fixture/occupy-api /srv/revival/data/amule/incoming && "
          "test \"$(stat -c %a /srv/revival/data/amule/incoming)\" = 750 && "
          "chmod 0750 /srv/revival/data/amule/temp && "
          f"! {SERVICE} start && chmod 0700 /srv/revival/data/amule/temp")
    SHELL(guest, f"{SERVICE} start && test -f {STATE}/apps/data/amule/core/test-state && "
          f"test ! -e {STATE}/apps/data/amule/raid.pending && "
          f"cmp {STATE}/apps/data/amule/raid.identity /srv/revival/data/amule/.revival-amule-id && "
          f"test \"$(stat -c %a {DATA}/incoming)\" = 750 && "
          f"/fixture/occupy-api acl-present {DATA}/incoming")
    verify_automatic_shutdown(guest)
    transfer_stage = f"{DATA}/.revival-media-transfer"
    SHELL(guest, f"mkdir -m 0700 {transfer_stage} && {SERVICE} start && "
          f"{SERVICE} summary | grep -Fq '\"payload_mounts\":\"shared\"' && "
          f"/fixture/occupy-api storage-isolation && {SERVICE} stop")
    SHELL(guest, f"chmod 0755 {transfer_stage} && {SERVICE} start && "
          f"{SERVICE} summary | grep -Fq '\"payload_mounts\":\"separate\"' && "
          f"{SERVICE} stop && rmdir {transfer_stage}")
    SHELL(guest, f"mkdir -m 0755 {DATA}/unpublished && printf 'private\\n' >{DATA}/unpublished/probe && "
          f"{SERVICE} start && {SERVICE} summary | grep -Fq '\"payload_mounts\":\"separate\"' && "
          f"test ! -e {JAIL_DATA}/unpublished && /fixture/occupy-api storage-isolation && "
          f"awk -v path={JAIL_DATA} '$5==path \"/incoming\" {{incoming=1}} "
          '$5==path "/temp" {temporary=1} END {exit !(incoming && temporary)}\' /proc/self/mountinfo && '
          f"test \"$(stat -c %a {DATA}/incoming)\" = 750 && "
          f"{SERVICE} stop && rm {DATA}/unpublished/probe && rmdir {DATA}/unpublished && "
          "echo 'PASS private sibling stays outside fallback mounts'")
    fallback = (f"awk -v path={JAIL_DATA} '$5==path \"/incoming\" {{incoming=1}} "
                '$5==path "/temp" {temporary=1} END {exit !(incoming && temporary)}\' /proc/self/mountinfo')
    SHELL(guest, f"/fixture/occupy-api acl-default {DATA}/incoming && {SERVICE} start && {fallback} && "
          f"{SERVICE} stop && /fixture/occupy-api acl-clear-default {DATA}/incoming && "
          "echo 'PASS incoming default ACL keeps separate mounts'")
    SHELL(guest, f"printf 'retained partial\\n' >{DATA}/temp/999.part && chmod 0600 {DATA}/temp/999.part && "
          f"chown 454:454 {DATA}/temp/999.part && /fixture/occupy-api {DATA}/temp/999.part && "
          f"{SERVICE} start && {fallback} && /fixture/occupy-api acl-present {DATA}/temp/999.part && "
          f"{SERVICE} stop && rm {DATA}/temp/999.part && "
          "echo 'PASS pre-existing partial ACL and metadata are retained in fallback'")
    verify_gate_lifecycle(guest)
    SHELL(guest, "revivalctl config set amule.incoming_dir complete && "
          "revivalctl config set amule.temp_dir partial && "
          "revision=$(revivalctl config get amule | sed -n 's/.*\"revision\":\"\\([0-9a-f]*\\)\".*/\\1/p') && "
          "test -n \"$revision\" && revivalctl config apply amule \"$revision\" && "
          f"{SERVICE} start && test {DATA}/complete -ef {JAIL_DATA}/complete && "
          f"test {DATA}/partial -ef {JAIL_DATA}/partial && "
          f"test ! -e {JAIL_DATA}/incoming && test ! -e {JAIL_DATA}/temp && "
          f"test -d {DATA}/incoming && test -d {DATA}/temp && {SERVICE} stop && sync && "
          "umount /srv/revival/data && echo 'PASS worker pins the source mount through teardown'")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("qemu", "root", "state", "kernel", "dtb", "payload", "cc", "console"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    os.umask(0o077)
    with tempfile.TemporaryDirectory(prefix="revival-amule-qemu-") as directory, args.console.open("w") as log:
        work = Path(directory)
        root = stage(args, work)
        disk = work / "system.raw"
        RELEASE["make_disk"](root, args.state, disk)
        command = ["-M", "versatilepb", "-cpu", "arm926", "-m", "256", "-nographic",
                   "-no-reboot", "-audio", "none", "-netdev", "user,id=lab,restrict=on",
                   "-device", "rtl8139,netdev=lab,romfile=", "-kernel", str(args.kernel),
                   "-dtb", str(args.dtb), "-drive", f"file={disk},if=scsi,format=raw",
                   "-append", "console=ttyAMA0,115200 root=/dev/sda1 rootwait ro rootflags=noload init=/bin/sh panic=-1"]
        for name in ("a", "b"):
            member = work / f"raid-{name}.raw"
            with member.open("xb") as file:
                file.truncate(256 * 1024**2)
            command += ["-drive", f"file={member},if=scsi,format=raw"]
        guest = pexpect.spawn(str(args.qemu), command, encoding="utf-8", codec_errors="replace", timeout=60)
        guest.logfile_read = log
        try:
            guest.expect(r"# $")
            verify(guest)
        finally:
            guest.close(force=True)
        RELEASE["check_root"](root, disk)
    print("PASS aMule ARM926 lifecycle and storage isolation on synthetic RAID")


if __name__ == "__main__":
    main()
