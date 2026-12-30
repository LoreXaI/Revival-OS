# Fragment only for the synthetic ARM926 guest.
grep -qw opt01.synthetic=1 /proc/cmdline || exit 99
set -x
tool=/mnt/storage-bbl-meta
save=/tmp/archive
mkdir -m 700 "$save"
"$tool" plan $parts "$save" >/tmp/status
cat /tmp/status
grep '^legacy ' /tmp/status
"$tool" save /dev/sdc3 /dev/sdb3 "$save" >/tmp/saved
cmp /tmp/status /tmp/saved
if "$tool" save $parts "$save"; then exit 30; fi
if "$tool" verify $parts "$save"; then exit 31; fi
exec 6<>/dev/sdb3 7<>/dev/sdc3
mdadm --assemble --readonly --update=bbl "$dev" /proc/self/fd/6 /proc/self/fd/7
test "$(cat "$md/array_state")" = readonly
test "$(cat "$md/degraded")" = 0
test "$(cat "$md/sync_action")" = idle
if "$tool" verify $parts "$save"; then exit 32; fi
mdadm --stop "$dev"
"$tool" verify $parts "$save" >/tmp/verified
cat /tmp/verified
sed 's/^legacy /ready /' /tmp/saved >/tmp/expected
cmp /tmp/expected /tmp/verified
exec 6>&- 7>&-
mdadm --assemble "$dev" $parts
mdadm --detail "$dev"
"$tool" plan $parts "$save" >/tmp/planned
cmp /tmp/planned /tmp/verified
test "$(cat "$md/degraded")" = 0
test "$(cat "$md/sync_action")" = idle
e2fsck -fn "$dev"
mount -t ext4 -o ro,noload "$dev" "$data"
(cd "$data" && sha256sum -c /mnt/payload.sha)
umount "$data"
/usr/sbin/revival-storage-health-c bbl "$md"
mdadm --stop "$dev"
"$tool" verify /dev/sdc3 /dev/sdb3 "$save"
echo META-PASS
