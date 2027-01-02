# SPDX-License-Identifier: GPL-3.0-or-later
# Embedded after mkfs by md.py in the synthetic guest only.
grep -qw opt01.synthetic=1 /proc/cmdline
test "$dev" = /dev/md0
test "$data" = /tmp/data
test "$parts" = "/dev/sdc3 /dev/sde3"
test -z "$(cat "$md/dev-sde3/bad_blocks")"
for i in 1 2 3 4 5; do cat payload >> "$data/big"; done
sync
saved_ra=$(cat "$ra")
echo 128 > "$ra"
exercise() {
    echo "GF-BEGIN $1"
    grep -qx "$2" "$md/sync_action"
    grep -qx "$3" "$md/degraded"
    grep -qx 128 "$ra"
    echo 3 > /proc/sys/vm/drop_caches
    dmesg -c >/dev/null
    dd if="$data/big" bs=131072 | sha256sum
    grep -qx "$2" "$md/sync_action"
    grep -qx "$3" "$md/degraded"
    dmesg -c | grep -E 'PLX |BUG:|WARNING: CPU:|Oops:|Call trace:'
    echo "GF-END $1 $2 $3"
}
exercise healthy idle 0
echo 1024 > "$md/sync_speed_max"
echo check > "$md/sync_action"
sleep 0.3
exercise check check 0
echo system > "$md/sync_speed_max"
wait_done
grep -qx 0 "$md/mismatch_cnt"
mdadm --manage "$dev" --fail /dev/sde3 --remove /dev/sde3
exercise degraded idle 1
echo 1024 > "$md/sync_speed_max"
mdadm --add "$dev" /dev/sdb3
sleep 0.3
exercise recover recover 1
echo system > "$md/sync_speed_max"
wait_done
grep -qx recover "$md/last_sync_action"
test -z "$(cat "$md/dev-sdb3/bad_blocks")"
exercise restored idle 0
echo "$saved_ra" > "$ra"
grep -qx "$saved_ra" "$ra"
parts="/dev/sdc3 /dev/sdb3"
