#!/bin/sh
set -eu
grep -qw opt01.synthetic=1 /proc/cmdline
test "$(uname -r)" = 6.12.119-opt01
test ! -e /sys/block/md0
cd /mnt
sha256sum -c checks
insmod raid1.ko
cmp /sys/module/raid1/notes/.note.gnu.build-id note
mkdir /tmp/mdadm /tmp/replay
dev=/dev/md0
md=/sys/block/md0/md
mdadm --assemble --run "$dev" /dev/sdb3 /dev/sdc3
test "$(cat "$md/metadata_version")" = 1.0
test "$(cat "$md/level")" = raid1
test "$(cat "$md/degraded")" = 0
cat /proc/mdstat
mount -t ext4 -o ro,nosuid,nodev,noexec "$dev" /tmp/replay
dmesg | grep 'EXT4-fs (md0): recovery complete'
(cd /tmp/replay; /mnt/probe recovered; sha256sum -c /mnt/payload.sha)
umount /tmp/replay
i=0
while test "$(cat "$md/sync_action")" != idle; do
    test "$i" -lt 400
    i=$((i+1))
    sleep 0.1
done
test "$(cat "$md/degraded")" = 0
e2fsck -fn "$dev"
echo FSCK-CLEAN
mdadm --stop "$dev"
mdadm --assemble --run --readonly "$dev" /dev/sdb3 /dev/sdc3
mount -t ext4 -o ro,noload,nosuid,nodev,noexec "$dev" /tmp/replay
(cd /tmp/replay; /mnt/probe recovered; sha256sum -c /mnt/payload.sha)
umount /tmp/replay
mdadm --stop "$dev"
echo REPLAY-PASS
