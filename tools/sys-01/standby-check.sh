# SPDX-License-Identifier: GPL-3.0-or-later
# QK-01 isolated guest, artificial /sys. Run with the 35 s experiment.
[ "$$" = 1 ] && [ -f /qk.ko ] && grep -qw qk_idle=1 /proc/cmdline || exit 1
qk_h=/run/revival-storage-health
qk_p=/run/revival-storage-protection
qk_d=/sys/block/sdx
full() {
    : >/run/qks
    revival-storage-health "$1"
    grep -q ' submit ' /run/qks
    [ ! -e "$qk_p/pending" ] && [ ! -e "$qk_p/overflow" ] || exit 1
    echo "full $2"
    echo "$2" >>/events
    cat /run/qks >>/events
}
fresh() {
    sleep 16
    full sample fresh
    [ "$(grep -c ' power .* 90$' /run/qks)" = 2 ]
}
cached() {
    : >/run/qks
    read -r old <"$qk_h/thermal"
    IFS= read -r receipt <"$qk_p/history" || [ -n "$receipt" ]
    revival-storage-health thermal
    grep -q " reuse $old$" /run/qks
    read -r cur <"$qk_h/thermal"
    IFS= read -r latest <"$qk_p/history" || [ -n "$latest" ]
    [ "$old" = "$cur" ] && [ "$latest" = "$receipt" ] || exit 1
    echo "reuse $1"
    echo "$1" >>/events
    cat /run/qks >>/events
}
: >/events
echo START
fresh
if [ -e /run/test-two-wakes ]; then
    : >/run/awake-sdx
    : >/run/awake-sdy
    echo 1 0 8 0 0 0 0 0 0 0 0 0 0 0 0 0 0 >"$qk_d/stat"
    echo 0 0 0 0 1 0 8 0 0 0 0 0 0 0 0 0 0 >/sys/block/sdy/stat
    full thermal both_active
    for i in 0 1; do
        grep -q " smart $i 0$" /run/qks
        grep -q ' block-io ' "$qk_h/power-$i"
        grep -q "^$i .* spinning " "$qk_h/thermal"
    done
    echo BOTH_VERIFIED >>/events
    sync
    echo QK_IDLE_DONE
    reboot -f
fi
cached first
full thermal single_use
fresh
mkdir -p /run/revival-storage-maintenance
: >/run/revival-storage-maintenance/active
full thermal maintenance
rm /run/revival-storage-maintenance/active
fresh
echo check >"$md/md/sync_action"
full thermal raid_check
echo idle >"$md/md/sync_action"
fresh
echo 1 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 >"$md/stat"
full thermal raid_activity
echo 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 >"$md/stat"
fresh
echo 99 >"$qk_d/diskseq"
full thermal replacement
grep -q '^0 sdx 99 standby ' "$qk_h/thermal"
echo 20 >"$qk_d/diskseq"
fresh
echo resuming >"$qk_d/device/power/runtime_status"
full thermal uncertain
grep -q '^0 sdx 20 host-suspended ' "$qk_h/thermal"
echo active >"$qk_d/device/power/runtime_status"
fresh
sleep 35
full thermal deadline
[ "$(grep -c ' power .* 90$' /run/qks)" = 2 ]
fresh
: >/run/awake-sdx
sleep 28
cached silent_change
sleep 30
full thermal rediscovered
grep -q '^0 sdx 20 spinning ' "$qk_h/thermal"
grep -q ' smart 0 0$' /run/qks
: >/run/awake-sdy
echo 1 0 8 0 0 0 0 0 0 0 0 0 0 0 0 0 0 >/sys/block/sdy/stat
full thermal natural_io
grep -q ' smart 1 0$' /run/qks
grep -q ' block-io ' "$qk_h/power-1"
grep -q '^1 sdy 21 spinning ' "$qk_h/thermal"
echo TRANSITIONS_VERIFIED >>/events
sync
echo QK_IDLE_DONE
reboot -f
