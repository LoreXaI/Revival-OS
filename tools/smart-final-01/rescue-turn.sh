#!/bin/busybox sh
# PID 1, synthetic ARM926 initramfs only. No path to switch_root.
set -eu
umask 077
export PATH=/bin:/sbin
bb=/bin/busybox
fail() { printf '%s\n' "LAB_REJECT $*"; exit 1; }
$bb mount -t proc -o ro,nosuid,nodev,noexec proc /proc
$bb mount -t sysfs -o ro,nosuid,nodev,noexec sysfs /sys
$bb mount -t devtmpfs -o ro,nosuid,noexec devtmpfs /dev
. /sbin/revival-usb-maintenance-state
. /lab-root
IFS= read -r scenario </lab-case
[ ! -e /sys/class/block/sda ] && [ ! -e /proc/mdstat ] || fail cold
: >/run/revival-usb-root.request
revival_usb_root ''
[ ! -e "$request" ] && [ -z "$device" ] || fail consumed
printf '%s\n' 'LAB_READY'
n=0
while [ ! -e /sys/class/block/sda2 ]; do
    n=$((n+1))
    [ "$n" -lt 30 ] || fail timeout
    $bb sleep 1
done
$bb mount -o remount,rw,nosuid,noexec /dev
select_usb_root || fail p1
[ "$device" = /dev/sda1 ] && [ ! -e /sys/class/block/sdb ] || fail unexpected
maintenance_select_state "$device" && [ "$state_device" = /dev/sda2 ] || fail p2
maintenance_clean && maintenance_mount ro || fail dirty
[ ! -e "$maintenance_path" ] || [ "$scenario" = held ] || fail latch
$bb umount "$maintenance_root"

arm_request() {
    maintenance_mount rw || fail arm
    $bb mkdir -p -m 0700 "$maintenance_path"
    printf '%s\n' "$maintenance_version" >"$maintenance_path/request"
    $bb sync
    $bb umount "$maintenance_root"
}
observe() {
    maintenance_clean && maintenance_mount ro || fail inspect
    for key in request held trial result; do
        value=$maintenance_path/$key
        case "$1/$key" in
            held/held) maintenance_marker "$value" || fail held ;;
            restored/result)
                maintenance_mode "$value" 0:0:600 && [ "$($bb cat "$value")" = rolled-back ] || fail result ;;
            *) [ ! -e "$value" ] && [ ! -L "$value" ] || fail "stale $key" ;;
        esac
    done
    $bb umount "$maintenance_root"
    printf '%s\n' "LAB_RECORDS $1"
}
case "$scenario" in
    invalid)
        arm_request
        # The real release tool must reject the absent bundle in both directions.
        if maintenance_gate "$device"; then fail invalid; fi
        [ ! -e "$maintenance_fresh" ] && [ ! -e "$maintenance_trial" ] || fail transient
        observe held ;;
    held)
        # Reboot, same p2. No implicit retry of a prior request.
        if maintenance_gate "$device"; then fail held; fi
        observe held
        : >/run/lab-stub
        /sbin/revival-usb-maintenance rollback
        observe restored
        maintenance_gate "$device" || fail clear
        printf '%s\n' 'LAB_CLEAR_BUT_VETO'
        # The source already occupies p1. Simulate the tool statuses only.
        arm_request
        maintenance_gate "$device" || fail auto
        observe restored
        [ ! -e "$maintenance_runtime" ] && [ ! -e "$maintenance_trial" ] || fail residue
        printf '%s\n' 'LAB_AUTO_RC0_BUT_VETO' ;;
    protect|combined|final)
        # Passive readback only. No automatic handoff after the USB appears.
        observe clear ;;
    *) fail scenario ;;
esac
[ ! -e "$request" ] && [ ! -e /proc/mdstat ] && [ ! -e /sys/class/block/sdb ] || fail end
$bb awk '$1 ~ /^\/dev\/sd/ || $2=="/newroot" {exit 1}' /proc/mounts
$bb sync
printf '%s\n' "LAB_END $scenario $(maintenance_boot_id)"
while :; do "$bb" sleep 1; done
