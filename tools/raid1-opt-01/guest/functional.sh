# Sourced only inside the synthetic guest, metadata 1.0 at end of member.
test "$mode" = functional
test "$metadata" = 1.0
test "$count" = 2
test "$parts" = " /dev/sdb3 /dev/sdc3"
grep -qx 0 "$md/dev-sdc3/offset"
dd if=/dev/zero of="$dev" bs=64K count=8 conv=fsync
mdadm --stop "$dev"
dd if=/dev/sdb3 of=/tmp/good bs=64K count=8
dd if=/dev/sdc3 of=/tmp/bad bs=64K count=8
cmp /tmp/bad /tmp/good
# Four distinct 64 KiB groups. First byte, word end, line end, last byte.
for off in 0 65539 131103 262143; do
    printf X | dd of=/dev/sdc3 bs=1 count=1 seek="$off" conv=notrunc,fsync
done
dd if=/dev/sdc3 of=/tmp/bad bs=64K count=8
if cmp /tmp/bad /tmp/good;then exit 26;fi
for op in check repair; do
    mdadm --assemble --run "$dev" $parts
    wait_done
    echo "$op" > "$md/sync_action"
    wait_done
    grep -qx "$op" "$md/last_sync_action"
    echo "MISMATCH $op $(cat "$md/mismatch_cnt")"
    grep -qx 512 "$md/mismatch_cnt"
    mdadm --stop "$dev"
    dd if=/dev/sdb3 of=/tmp/p bs=64K count=8
    dd if=/dev/sdc3 of=/tmp/q bs=64K count=8
    cmp /tmp/good /tmp/p
    if test "$op" = check; then cmp /tmp/bad /tmp/q; else cmp /tmp/good /tmp/q; fi
done
mdadm --assemble --run "$dev" $parts
wait_done
clean_check check
echo 1024 > "$md/sync_speed_max"
echo check > "$md/sync_action"
sleep 0.3
grep -qx check "$md/sync_action"
cat /proc/mdstat
echo idle > "$md/sync_action"
wait_done
echo system > "$md/sync_speed_max"
clean_check check
echo CANCEL-RESUMED
