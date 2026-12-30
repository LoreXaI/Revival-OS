# Fragment only for the synthetic ARM926 guest.
grep -qw opt01.synthetic=1 /proc/cmdline || exit 99
set -x
tool=/mnt/storage-bbl-meta
save=/tmp/archive
mkdir -m 700 "$save"
"$tool" plan $parts "$save" >/tmp/pre
grep '^legacy ' /tmp/pre
mdadm --assemble "$dev" $parts
test "$(cat "$md/degraded")" = 0
test "$(cat "$md/sync_action")" = idle
echo 20 >"$md/safe_mode_delay"
mount -t ext4 -o rw,noatime "$dev" "$data"
echo synthetic >"$data/marker"
sync
grep -qx active "$md/array_state"
for d in $parts; do
    mdadm --examine "$d"
    dd if="$d" bs=512 count=1 skip=131056 2>/dev/null | dd bs=1 count=8 skip=208 2>/dev/null | od -An -tx1
done
"$tool" plan $parts "$save" >/tmp/live
cat /tmp/live
cmp /tmp/pre /tmp/live
if "$tool" save $parts "$save"; then exit 31; fi
grep -qx active "$md/array_state"
umount "$data"
mdadm --stop "$dev"
"$tool" save $parts "$save" >/tmp/post
cmp /tmp/post /tmp/pre
echo RW-PLAN-PASS
