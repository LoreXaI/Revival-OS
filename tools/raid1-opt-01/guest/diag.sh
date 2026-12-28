# Active time around check only. Never write binary to a disk.
test "$tag" = DIAG
test -e /proc/raid1_cmp
echo 8192 > "$md/sync_speed_max"
for kind in 2 1;do
    echo check > "$md/sync_action"
    grep -qx check "$md/sync_action"
    exec 7<>/proc/raid1_cmp
    printf '%s' "$kind" >&7
    sleep 2
    printf 0 >&7
    grep -qx check "$md/sync_action"
    cat <&7 > "/tmp/rc-$kind"
    exec 7>&-
    echo "RC01-$kind-start"
    base64 "/tmp/rc-$kind"
    echo "RC01-$kind-end"
    wait_done
    grep -qx 0 "$md/mismatch_cnt"
done
echo system > "$md/sync_speed_max"
