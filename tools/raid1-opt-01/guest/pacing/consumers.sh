# Healthy synthetic pair only. Functional checks outside the balanced series.
case "$tag" in REF) depth=4;; C4) depth=2;; *) exit 54;; esac
echo "$depth" > "$ctl/depth08"
grep -qx "$depth" "$ctl/depth08"
echo Y > "$ctl/gate08"
echo 8192 > "$md/sync_speed_max"
echo check > "$md/sync_action"
grep -qx check "$md/sync_action"
./dual
grep -qx check "$md/sync_action"
echo system > "$md/sync_speed_max"
wait_done
grep -qx 0 "$md/mismatch_cnt"
umount "$data"
mount -o noatime "$dev" "$data"
chmod 755 "$data"
chmod 644 "$data/payload"
. /mnt/writer.sh
. /mnt/services.sh
echo N > "$ctl/gate08"
echo 4 > "$ctl/depth08"
echo CONSUMERS-PASS
