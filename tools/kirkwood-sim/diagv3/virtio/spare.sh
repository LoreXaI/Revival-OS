# The fault is persistent at LBA 32768 on the first spare (sdd3).
test "$side" = sdb
echo system > "$md/sync_speed_max"
wait_done
grep -qx recover "$md/last_sync_action"
dmesg | grep -F 'I/O error, dev sdd, sector 34816 ' | grep -F '(WRITE)'
cat /proc/mdstat
state=$(cat "$md/dev-sdd3/state")
echo SPARE-STATE "$(cat "$md/degraded")" "$(cat "$md/sync_action")" "$state"
case ",$state," in *,write_error,*want_replacement,*) :;; *) exit 31;; esac
for attr in bad_blocks unacknowledged_bad_blocks; do
    echo "$attr"
    cat "$md/dev-sdd3/$attr"
done
# MD can still report [UU]. Compare private component data without prompting
# read repair via the array. Only remove the spare after checking the peer.
sync
echo 3 > /proc/sys/vm/drop_caches
dd if=/dev/sdc3 of=/tmp/peer bs=4096 skip="$block" count=1
dd if=/dev/sdd3 of=/tmp/spare bs=4096 skip="$block" count=1
cmp /tmp/reference /tmp/peer
sha256sum /tmp/peer /tmp/spare
test "$(wc -c < /tmp/spare)" -eq 4096
if cmp -s /tmp/reference /tmp/spare; then exit 32; fi
# Validate ordinary reads even when [UU] still hides a stale block.
readback
echo BAD-RANGE-OK
mdadm --manage "$dev" --fail /dev/sdd3 --remove /dev/sdd3
grep -qx 1 "$md/degraded"
test ! -e "$md/dev-sdd3"
readback
echo 1024 > "$md/sync_speed_max"
mdadm --add "$dev" /dev/sde3
sleep 0.3
grep -qx recover "$md/sync_action"
readback
grep -qx recover "$md/sync_action"
echo REPLACEMENT
echo system > "$md/sync_speed_max"
wait_done
grep -qw in_sync "$md/dev-sde3/state"
test -z "$(cat "$md/dev-sde3/bad_blocks")"
echo REPLACEMENT-OK "$(cat "$md/dev-sde3/state")"
