# Fresh zeroed synthetic members, no writes to the data area before this point.
grep -qx 0 "$md/dev-sdb3/offset"
grep -qx 0 "$md/dev-sdc3/offset"
case "$mode" in fault0) side=sdb;; fault1) side=sdc;; esac
echo 2 > "/sys/block/$side/device/timeout"
for attr in "/sys/block/$side/device/scsi_disk/"*/max_retries; do echo 0 > "$attr"; grep -qx 0 "$attr"; done
sector=34816
if test "$mode" = fault1; then
    grep -qx 130944 /sys/block/md0/size
    echo 130816 > "$md/sync_min"
    sector=132864
fi
echo FAULT-BEGIN
cat /proc/uptime; cat /proc/mdstat
echo check > "$md/sync_action"
wait_done
grep -qx check "$md/last_sync_action"
echo "FAULT-MISMATCH $(cat "$md/mismatch_cnt")"
dmesg |tail -30
dmesg |grep -E 'error|corrected' |tail -15
dmesg |grep -F "I/O error, dev $side, sector $sector " |grep -F "(READ)"
echo FAULT-EIO
grep -qx 0 "$md/sync_min"
clean_check check
echo "FAULT-CLEAN $side"
