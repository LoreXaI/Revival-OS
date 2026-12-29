# Actual 4 KiB truncated MD unit at the end of the array.
mdadm --stop "$dev"
printf Z | dd of=/dev/sdc3 bs=1 count=1 seek=67043327 conv=notrunc,fsync
for op in check repair; do
    mdadm --assemble --run "$dev" $parts
    wait_done
    echo 130936 > "$md/sync_min"
    echo "$op" > "$md/sync_action"
    wait_done
    grep -qx 8 "$md/mismatch_cnt"
    mdadm --stop "$dev"
    dd if=/dev/sdb3 of=/tmp/l bs=4096 skip=16367 count=1
    dd if=/dev/sdc3 of=/tmp/r bs=4096 skip=16367 count=1
    if test "$op" = check; then
        if cmp /tmp/l /tmp/r; then exit 31; fi
    else
        cmp /tmp/l /tmp/r
    fi
done
mdadm --assemble --run "$dev" $parts
wait_done
clean_check check
echo TAIL-PASS 8 8
