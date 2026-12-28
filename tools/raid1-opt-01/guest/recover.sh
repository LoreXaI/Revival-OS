# Boot-local failure, recovery and independent readback from the rebuilt device.
test "$mode" = functional
test "$parts" = " /dev/sdb3 /dev/sdc3"
mdadm --manage "$dev" --fail /dev/sdc3 --remove /dev/sdc3
grep -qx 1 "$md/degraded"
mount -o ro,noload "$dev" "$data"
(cd "$data" && sha256sum -c /mnt/payload.sha)
umount "$data"
echo 1024 > "$md/sync_speed_max"
mdadm --add "$dev" /dev/sdd3
sleep 0.3
grep -qx recover "$md/sync_action"
cat /proc/mdstat
echo system > "$md/sync_speed_max"
wait_done
grep -qx recover "$md/last_sync_action"
clean_check check
mdadm --stop "$dev"
mdadm --assemble --readonly --run "$dev" /dev/sdd3
grep -qx 1 "$md/degraded"
mount -o ro,noload "$dev" "$data"
(cd "$data" && sha256sum -c /mnt/payload.sha)
umount "$data"
e2fsck -fn "$dev"
mdadm --stop "$dev"
parts="/dev/sdb3 /dev/sdd3"
mdadm --assemble --run "$dev" $parts
wait_done
echo RECOVERY-VERIFIED
