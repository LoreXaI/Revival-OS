# Existing opt01.synthetic=1 guard and disposable guests only.
grep -qx 0 /sys/block/md0/md/dev-sdb3/offset
grep -qx 0 /sys/block/md0/md/dev-sdc3/offset
md=/sys/block/md0/md
echo 1024 > "$md/sync_speed_max"
echo check > "$md/sync_action"
sleep 0.3
test "$(cat "$md/sync_action")" = check
run_dose local 4 128 1 128
echo idle > "$md/sync_action"
test "$(cat "$md/sync_action")" = idle
echo system > "$md/sync_speed_max"
grep -E '^(pgscan_kswapd|pgscan_direct|oom_kill) ' /proc/vmstat
run_dose local 4 128 2 128
grep -E '^(pgscan_kswapd|pgscan_direct|oom_kill) ' /proc/vmstat
run_dose local 4 128 3 128
