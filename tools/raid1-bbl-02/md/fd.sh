# Fragment only for the synthetic ARM926 guest.
grep -qw opt01.synthetic=1 /proc/cmdline || exit 99
set -x
for d in $parts; do mdadm --examine "$d"; done
exec 6<>/dev/sdb3 7<>/dev/sdc3
mdadm --assemble --readonly --update=bbl "$dev" /proc/self/fd/6 /proc/self/fd/7
exec 6>&- 7>&-
test "$(cat "$md/array_state")" = readonly
test "$(cat "$md/degraded")" = 0
test "$(cat "$md/sync_action")" = idle
cat /proc/mdstat
mdadm --detail "$dev"
mdadm --stop "$dev"
for d in $parts; do mdadm --examine "$d"; done
mdadm --assemble "$dev" $parts
mdadm --detail "$dev"
test "$(cat "$md/degraded")" = 0
test "$(cat "$md/sync_action")" = idle
e2fsck -fn "$dev"
mount -t ext4 -o ro,noload "$dev" "$data"
(cd "$data" && sha256sum -c /mnt/payload.sha)
umount "$data"
/usr/sbin/revival-storage-health-c bbl "$md"
mdadm --stop "$dev"
for d in $parts; do mdadm --examine "$d"; done
