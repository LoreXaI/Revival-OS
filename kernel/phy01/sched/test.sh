#!/bin/sh
# Disposable images of guest.py only. Two commands avoid overlapping the benchmarks.
set -eu
cd /run
for disk in sdb sdc; do
    test "$(cat /sys/block/$disk/device/model | tr -d ' ')" = QEMUHARDDISK
    test "$(cat /sys/block/$disk/size)" = 131072
done
snapshot() {
    for f in /proc/interrupts /proc/softirqs /proc/stat /proc/$$/status /proc/$$/schedstat /proc/sys/kernel/sched_schedstats; do
        echo "FILE $f"
        if test -r "$f"; then cat "$f"; else echo ABSENT; fi
    done
}
if test "${2:-}" = proc; then
    snapshot >native-before.bin
    /mnt/cost "$1" >cost.bin
    snapshot >native-after.bin
    exit 0
fi
if test "$1" != native; then
    mdadm --create /dev/md0 --metadata=1.0 --level=1 --raid-devices=2 --assume-clean --run /dev/sdb3 /dev/sdc3
    md=/sys/block/md0/md
    echo 8192 >"$md/sync_speed_max"
    mkfifo ctl
    /mnt/collect 80 0 65535 12000 <ctl >check.bin 2>notice &
    owner=$!
    exec 3>ctl
    n=0
    until grep -qx READY notice; do
        n=$((n+1))
        test "$n" -lt 100
        sleep 0.01
    done
    /mnt/cost burn 3>&- &
    load=$!
    echo check >"$md/sync_action"
    wait "$load"
    sleep 2
    cat "$md/sync_completed"
    printf S >&3
    exec 3>&-
    wait "$owner"
    cat notice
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
fi
mkdir /run/save
mount /dev/sde /run/save
cp native-before.bin native-after.bin cost.bin /run/save/
if test "$1" != native; then cp check.bin /run/save/; fi
umount /run/save
echo PASS-SCHED
