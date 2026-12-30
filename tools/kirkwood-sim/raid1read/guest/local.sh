# Sourced only inside a disposable guest. All devices are synthetic.
grep -qw opt01.synthetic=1 /proc/cmdline
test "$dev" = /dev/md0
ra=/sys/block/md0/queue/read_ahead_kb
watch=/proc/rdwatch
selector=/sys/module/raid1/parameters/read_region_kb
initial=$(cat "$ra")
set +x
for profile in \
    old:128:0:64:16 new:1024:0:64:16 new:128:0:1024:16 hot:128:0:1024:16 \
    full:128:0:64:264 full:1024:0:64:264 full:4096:0:64:264 \
    full:4096:4096:64:264 full:1024:4096:64:264 full:128:4096:64:264 \
    will:128:4096:64:264 will:128:0:64:264 \
    stop:128:0:64:13 stop:4096:4096:64:13; do
    IFS=:; set -- $profile; unset IFS
    echo "$2" > "$ra"
    echo "$3" > "$selector"
    test "$(cat "$selector")" = "$3"
    if test "$1" != hot; then sync; echo 3 >/proc/sys/vm/drop_caches; fi
    echo PROFILE "$profile"
    echo 1 > "$watch"
    /mnt/local "$1" "$4" "$5"
    sleep 0.1
    cat "$watch"
    echo DECISIONS $(cat /sys/module/raid1/parameters/region_decisions)
    echo COMPLETE "$profile"
done
echo 0 > "$selector"
echo "$initial" > "$ra"
test "$(cat "$ra")" = "$initial"
test "$(cat "$selector")" = 0
echo RA-RESTORED "$initial"
