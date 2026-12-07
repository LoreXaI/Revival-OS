#!/bin/sh
# Bounded TS-419P+ trial. Only the established thermal owner and this trial
# may write to the PIC, and the proven full-speed command is the fallback.
set -eu
umask 077
export LC_ALL=C

production=1
sys=/sys
run=/run
dev=/dev
thermal=/usr/sbin/revival-thermal
full=/usr/libexec/revival/thermal/qcontrol
profile=/usr/libexec/revival/thermal/qcontrol-fan.lua
duration=165
interval=5
disk_interval=30
if [ "$#" -eq 3 ] && [ "$1" = --fixture ]; then
    production=0
    root=$2
    sys=$root/sys run=$root/run dev=$root/dev
    thermal=$root/thermal full=$root/qcontrol profile=$root/profile
    duration=4 interval=1 disk_interval=1
    set -- "$root/trial" "$3"
fi
[ "$#" -eq 2 ] || exit 2
trial=$1
speed=$2
case "$speed" in high|medium) ;; *) exit 2 ;; esac
md=$sys/class/block/md0/md

report() { printf 'REVIVAL_FAN_TRIAL %s\n' "$*"; }
fail() { report "$*" >&2; exit 1; }
uptime_seconds() { read -r seconds rest </proc/uptime && printf '%s\n' "${seconds%%.*}"; }

soc_temp() {
    local zone selected=
    for zone in "$sys"/class/thermal/thermal_zone[0-9]*; do
        [ -r "$zone/type" ] && [ "$(cat "$zone/type")" = kirkwood_thermal ] || continue
        [ -z "$selected" ] || return 1
        selected=$zone/temp
    done
    [ -n "$selected" ] && awk 'NR==1 && /^[0-9]+$/ && $1>0 && $1<=125000 {print $1; valid=1}
        END {exit !(NR==1 && valid)}' "$selected"
}

here=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
. "$here/fan-sensors.sh"

if [ "$production" -eq 1 ]; then
    export PATH=/usr/sbin:/usr/bin:/sbin:/bin
    [ "$(id -u)" = 0 ] && [ "$(uname -r)" = 6.12.119-hw1-revival-direct-services ] &&
        [ "$(cat /etc/revival/release)" = 1.0-stable-rc1 ] || fail wrong-platform
    [ ! -e /var/lib/revival-state/storage-standby ] && [ ! -L /var/lib/revival-state/storage-standby ] || fail standby-policy-active
    /usr/libexec/revival/thermal/thermal-checkpoint.sh --check-uart || fail uart-unavailable
fi
[ -x "$trial" ] && [ -x "$full" ] || fail actuator-unavailable
cd /
exec 8>"$run/revival-fan-trial.lock"
flock -n 8 || fail already-running
"$thermal" ready || fail baseline-unavailable
read -r mode <"$run/revival-thermal/chassis-mode"
read -r threshold <"$run/revival-thermal/threshold"
[ "$mode" = fan-only ] || fail unexpected-baseline
soc=$(soc_temp) && fan_disk_pair || fail sensors-unavailable
[ "$soc" -le 42000 ] && [ "$hdd0" -le 35 ] && [ "$hdd1" -le 35 ] || fail too-warm-to-start

restore() {
    local outcome=$?
    trap - EXIT HUP INT TERM
    if flock -n 9; then
        timeout -s TERM -k 1 3 "$full" --direct -c "$profile" fanspeed full 8>&- 9>&- || outcome=1
        flock -u 9
    fi
    "$thermal" start "$threshold" fan-only 8>&- 9>&- || outcome=1
    if [ "$outcome" -eq 0 ]; then report full-profile-restored; else report check-full-profile; fi
    exit "$outcome"
}

exec 9>"$run/revival-ts41x-thermal.lock"
trap restore EXIT
trap 'exit 1' HUP INT TERM
"$thermal" stop 8>&- 9>&- || fail baseline-stop-failed
flock -n 9 || fail pic-owner-busy
start=$(uptime_seconds)
next_disk=$start
deadline=$((start + duration))
while :; do
    now=$(uptime_seconds)
    [ "$now" -lt "$deadline" ] || break
    [ ! -e "$run/revival-supervision/shutdown" ] || break
    soc=$(soc_temp) || { report fallback=soc-unavailable; break; }
    [ "$soc" -lt 45000 ] && [ "$soc" -lt "$threshold" ] || { report fallback=soc-hot; break; }
    if [ "$now" -ge "$next_disk" ]; then
        fan_disk_pair || { report fallback=disk-telemetry; break; }
        [ "$hdd0" -lt 38 ] && [ "$hdd1" -lt 38 ] || { report fallback=disk-hot; break; }
        next_disk=$((now + disk_interval))
    fi
    [ "$(uptime_seconds)" -lt "$deadline" ] || break
    event=$(timeout -s TERM -k 1 3 "$trial" --direct -c "$profile" chassis-poll keep "$speed" 8>&- 9>&-) ||
        { report fallback=pic-command; break; }
    case "$event" in
        'REVIVAL_PIC_EVENT read=sampled indicator=unchanged fan=normal power='*|\
        'REVIVAL_PIC_EVENT read=sampled indicator=unchanged fan=unknown power='*) ;;
        *) report fallback=pic-event; break ;;
    esac
    report "requested=$speed soc_mC=$soc hdd0_C=$hdd0 hdd1_C=$hdd1 elapsed_s=$((now - start))"
    sleep "$interval" 8>&- 9>&-
done
