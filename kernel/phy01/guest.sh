#!/bin/sh
# Only inside disposable VersatilePB. The host runner creates the serials.
set -eu
cd /run
test "$(cat /sys/block/sdb/device/model | tr -d ' ')" = QEMUHARDDISK
test "$(cat /sys/block/sdc/device/model | tr -d ' ')" = QEMUHARDDISK
test "$(cat /sys/block/sdb/size)" = 131072
test "$(cat /sys/block/sdc/size)" = 131072
ifconfig lo up
stats() {
    head -1 /proc/stat
    grep -E '^(intr |softirq |ctxt )' /proc/stat | cut -d' ' -f1-2
    grep -E '^(MemAvailable|VmallocUsed):' /proc/meminfo
}
run() {
    echo "CASE $1"
    stats
    /mnt/fixture
    stats
}
start() {
    test "$2" = 0 || test "$2" = 45188 || test "$2" = 45189
    rm -f ctl notice
    mkfifo ctl
    /mnt/collect "$1" "$2" 65535 12000 <ctl >"$3.bin" 2>notice &
    owner=$!
    exec 3>ctl
    n=0
    until grep -qx READY notice; do
        n=$((n+1))
        test "$n" -lt 100
        sleep 0.01
    done
}
stop() {
    printf S >&3
    exec 3>&-
    wait "$owner"
    cat notice
}
if [ "$1" != extra ]; then
    run warm
    if [ "$1" = control ]; then
        test ! -e /proc/phy01
        for i in 1 2 3 4 5; do run c$i; done
        exit 0
    fi
    /mnt/fixture fault
    start 64 0 lost
    kill -9 "$owner"
    exec 3>&-
    wait "$owner" || :
    /mnt/fixture fault
    for i in 1 2 3 4 5; do
        run off$i
        start 12 45188 tcp$i
        run on$i
        stop
        run after$i
    done
    for mask in 1 2 4 8 32 64 127; do
        port=0
        test $((mask & 12)) = 0 || port=45188
        start "$mask" "$port" g$mask
        run g$mask
        stop
    done
    start 12 45188 burst
    /mnt/fixture burst
    stop
    start 12 45189 filter
    run filter
    stop
fi
mdadm --create /dev/md0 --metadata=1.0 --level=1 --raid-devices=2 --assume-clean --run /dev/sdb3 /dev/sdc3
md=/sys/block/md0/md
echo 8192 >"$md/sync_speed_max"
if [ "$1" = extra ]; then start 16 0 solo; else start 80 0 md; fi
echo check >"$md/sync_action"
sleep 5
cat "$md/sync_completed"
stop
n=0
until grep -qx idle "$md/sync_action"; do
    sleep 1
    n=$((n+1))
    test "$n" -lt 20
done
grep -qx check "$md/last_sync_action"
grep -qx 0 "$md/degraded"
grep -qx 0 "$md/mismatch_cnt"
mdadm --stop /dev/md0
if [ "$1" != extra ]; then /mnt/fixture fault; fi
mkdir -p /run/save
mount /dev/sde /run/save
if [ "$1" = extra ]; then
    cp solo.bin /run/save/
else
    cp burst.bin tcp*.bin md.bin filter.bin g*.bin /run/save/
fi
umount /run/save
echo PASS-ALL
