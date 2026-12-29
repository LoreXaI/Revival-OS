# Additional isolated mismatch and tail checks before the historical fixture.
# Each phase runs on a closed synthetic array. Metadata 1.0, data offset 0.
grep -qx 130944 /sys/block/md0/size
grep -qx 0 "$md/dev-sdc3/offset"
dd if=/dev/zero of="$dev" bs=64K count=4 conv=fsync
dd if=/dev/zero of="$dev" bs=64K seek=1019 count=4 conv=notrunc,fsync
for slot in 0 1019; do
    mdadm --stop "$dev"
    dd if=/dev/sdb3 of=/tmp/x bs=64K skip="$slot" count=4
    dd if=/dev/sdc3 of=/tmp/y bs=64K skip="$slot" count=4
    cmp /tmp/x /tmp/y
    # Change one byte in only one of four 64 KiB pieces.
    printf Y | dd of=/dev/sdc3 bs=1 count=1 seek=$(((slot+4)*65536-1)) conv=notrunc,fsync
    dd if=/dev/sdc3 of=/tmp/z bs=64K skip="$slot" count=4
    if cmp /tmp/x /tmp/z; then exit 29; fi
    for op in check repair; do
        mdadm --assemble --run "$dev" $parts
        wait_done
        echo "$op" > "$md/sync_action"
        wait_done
        grep -qx "$op" "$md/last_sync_action"
        echo "ONE $slot $op $(cat "$md/mismatch_cnt")"
        mdadm --stop "$dev"
        dd if=/dev/sdb3 of=/tmp/p bs=64K skip="$slot" count=4
        dd if=/dev/sdc3 of=/tmp/q bs=64K skip="$slot" count=4
        cmp /tmp/x /tmp/p
        if test "$op" = check; then cmp /tmp/z /tmp/q; else cmp /tmp/x /tmp/q; fi
    done
    mdadm --assemble --run "$dev" $parts
    wait_done
done
