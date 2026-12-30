# Fragment only for the synthetic ARM926 guest.
grep -qw opt01.synthetic=1 /proc/cmdline || exit 99
set -x
tool=/mnt/storage-bbl-meta
save=/tmp/archive
mkdir -m 700 "$save"
for f in role0.bin role1.bin manifest; do
    cp /mnt/"$f" "$save/"
    chmod 0600 "$save/$f"
done
"$tool" reconcile /dev/sdc3 /dev/sdb3 "$save" >/tmp/recheck
cat /tmp/recheck
grep '^mixed ' /tmp/recheck
if "$tool" verify $parts "$save"; then exit 31; fi
if "$tool" save $parts "$save"; then exit 32; fi
mdadm --assemble --readonly --update=bbl "$dev" $parts
test "$(cat "$md/array_state")" = readonly
test "$(cat "$md/degraded")" = 0
test "$(cat "$md/sync_action")" = idle
mdadm --stop "$dev"
"$tool" verify $parts "$save" >/tmp/verified
"$tool" reconcile /dev/sdc3 /dev/sdb3 "$save" >/tmp/after
cmp /tmp/verified /tmp/after
cat /tmp/verified
sed 's/^mixed /ready /' /tmp/recheck >/tmp/expected
cmp /tmp/expected /tmp/verified
mdadm --assemble "$dev" $parts
test "$(cat "$md/degraded")" = 0
test "$(cat "$md/sync_action")" = idle
e2fsck -fn "$dev"
mount -t ext4 -o ro,noload "$dev" "$data"
(cd "$data" && sha256sum -c /mnt/payload.sha)
umount "$data"
/usr/sbin/revival-storage-health-c bbl "$md"
mdadm --stop "$dev"
echo RECONCILE-PASS
