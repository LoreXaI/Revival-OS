# Sourced only inside the pinned, disposable ARM926 guest.
grep -qw opt01.synthetic=1 /proc/cmdline
test "$parts" = " /dev/sdb3 /dev/sdc3"
test "$metadata" = 1.0
test "$dev" = /dev/md0
grep -qx 0 "$md/dev-sdb3/offset"
grep -qx 0 "$md/dev-sdc3/offset"
grep -qx 130944 /sys/block/md0/size
case "$mode" in
  fault0|transition) side=sdb; peer=sdc; sector=34816;;
  fault1) side=sdc; peer=sdb; sector=132864;;
  *) exit 25;;
esac
sel=/sys/module/raid1/parameters/read_region_kb
grep -qx 0 "$sel"
echo 2 > "/sys/block/$side/device/timeout"
for attr in "/sys/block/$side/device/scsi_disk/"*/max_retries; do echo 0 > "$attr"; grep -qx 0 "$attr"; done
lba=$((sector - 2048))
block=$((lba / 8))
ra=/sys/block/md0/queue/read_ahead_kb
orig=$(cat "$ra")
echo 0 > "$ra"
dd if=payload of=/tmp/reference bs=4096 count=1 skip=$((block % 2048))
dd if=/tmp/reference of="$dev" bs=4096 seek="$block" count=1 conv=fsync
sleep 1
grep -qx clean "$md/array_state"
if test "$mode" = fault0; then
    mdadm --readonly "$dev"
    grep -qx readonly "$md/array_state"
fi
grep -qx idle "$md/sync_action"
echo 4096 > "$sel"
grep -qx 4096 "$sel"
readback() {
    sync
    echo 3 >/proc/sys/vm/drop_caches
    /mnt/read "$block" > /tmp/got
    cmp /tmp/reference /tmp/got
    sha256sum /tmp/got
}
echo RETRY-BEGIN "$side" "$lba"
readback
if test "$mode" != transition; then
dmesg |tail -22
dmesg |grep -F "I/O error, dev $side, sector $sector " |grep -F "(READ)"
dmesg |grep -F "redirecting sector $lba to other mirror: ${peer}3"
grep -qx idle "$md/sync_action"
grep -qx 0 "$md/degraded"
echo REDIRECT-OK
echo 0 > "$sel"
grep -qx 0 "$sel"
echo "$orig" > "$ra"
grep -qx "$orig" "$ra"
readback
mdadm --stop "$dev"
echo RR-RETURN
echo "VERIFIED $tag $mode $level $count $metadata"
exit 0
fi
wait_done
mdadm --manage "$dev" --fail "/dev/${side}3" --remove "/dev/${side}3"
grep -qx 1 "$md/degraded"
readback
echo DEGRADED-OK
echo 1024 > "$md/sync_speed_max"
mdadm --add "$dev" /dev/sdd3
sleep 0.3
grep -qx recover "$md/sync_action"
readback
echo RECOVER-READ
echo system > "$md/sync_speed_max"
wait_done
grep -qx recover "$md/last_sync_action"
readback
echo 0 > "$sel"
grep -qx 0 "$sel"
echo "$orig" > "$ra"
grep -qx "$orig" "$ra"
readback
clean_check check
parts="/dev/${peer}3 /dev/sdd3"
echo RR-RETURN
