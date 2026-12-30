#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# Only under isolated VersatilePB with a read-only system and no member disks.
set -eu
export PATH=/sbin:/bin:/usr/sbin:/usr/bin
cd /
mount -t proc proc /proc
mount -t sysfs -o ro sysfs /sys
mount -t tmpfs -o mode=0755 tmpfs /run
mount -t tmpfs -o mode=1777 tmpfs /tmp
grep -q ' / ext4 ro,' /proc/mounts
grep -q ' /mnt ext4 ro,' /proc/mounts
test ! -d /sys/class/block/md0/md
sha256sum -c /mnt/manifest
D=/run/revival-supervision
W=/usr/sbin/revival-supervise
S=/etc/init.d/S58revival-supervise
SN=/usr/libexec/revival/supervise-native

until_true() {
    left=$1
    shift
    until "$@"; do
        left=$((left-1))
        test "$left" -gt 0
        usleep 100000
    done
}
free() (exec 7<"$1"; flock -n 7)
find_worker() {
    for f in /proc/[0-9]*/fd/8; do
        [ "$f" -ef "$D/worker.lock" ] || continue
        who=${f%/fd/8}
        [ "$who/exe" -ef "$1" ] && return 0
    done
    return 1
}
expect_mode() {
    "$W" status | grep -Fx "mode=$1"
    "$W" status | grep -Fx 'raid=absent'
}
stop() {
    "$S" stop
    expect_mode shutdown
    if "$W" resume; then exit 1; fi
    until_true 200 free "$D/worker.lock"
    free "$D/check.lock"
}

# S58 owns startup. The private binary alone would reject the absent runtime.
test ! -e "$D"
"$S" start
until_true 50 test -s "$D/snapshot"
until_true 20 find_worker "$SN"
test "$(stat -c '%u:%g:%a' "$D")" = 0:0:755
expect_mode normal
"$W" run
test "$who/exe" -ef "$SN"
"$W" maintenance
expect_mode maintenance
"$W" check
expect_mode maintenance
"$W" resume
expect_mode normal
stop
echo PASS_NATIVE

# The only modification is a temporary view in this VM. Stay in maintenance
# throughout so that no command in the hidden directory is needed.
: > "$D/maintenance"
rm "$D/shutdown"
mount -t tmpfs -o mode=0755 tmpfs /usr/libexec/revival
test ! -e "$SN"
"$S" start
until_true 50 find_worker /bin/busybox
until_true 50 grep -qx mode=maintenance "$D/snapshot"
expect_mode maintenance
stop
umount /usr/libexec/revival
sha256sum -c /mnt/manifest
echo PASS_SHELL
