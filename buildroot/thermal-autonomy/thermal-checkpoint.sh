#!/bin/sh
# Foreground checkpoint. Its only actuator request is "fanspeed full".
set -eu
umask 077
case "$0" in */*) directory=${0%/*} ;; *) directory=. ;; esac
script_dir=$(CDPATH='' cd -- "$directory" && pwd)
profile=$script_dir/qcontrol-fan.lua

uart1_ready() {
    [ -c /dev/ttyS1 ] && awk '
        $1 == "1:" {
            for (i=2; i<=NF; i++) if (tolower($i) ~ /^mmio:0x0*f1012100$/) found=1
        }
        END { exit !found }
    ' /proc/tty/driver/serial
}

if [ "$#" -eq 1 ] && [ "$1" = --check-uart ]; then
    uart1_ready
    exit
fi

validate_threshold() {
    case "$1" in
        ''|*[!0-9]*|???????*) printf '%s\n' 'invalid STOP_MC' >&2; return 2 ;;
    esac
    if [ "$1" -lt 1 ] || [ "$1" -gt 125000 ]; then
        printf '%s\n' 'STOP_MC outside the accepted input range' >&2
        return 2
    fi
}

if [ "${1:-}" = --validate-threshold ] && [ "$#" -eq 2 ]; then
    validate_threshold "$2"
    exit
fi
stop=${1:-}
validate_threshold "$stop"
shift
sys=/sys
run=/run
qcontrol=/usr/sbin/qcontrol
if [ -x "$script_dir/qcontrol" ]; then qcontrol=$script_dir/qcontrol; fi
interval=5
physical=1
service=
if [ "${1:-}" = --fixture ] && [ "$#" -ge 4 ]; then
    sys=$2
    run=$3
    qcontrol=$4
    interval=1
    physical=0
    shift 4
fi
if [ "${1:-}" = --service ] && [ "$#" -eq 2 ] && [ -d "$2" ]; then
    service=$2
    if [ "$physical" -eq 1 ]; then qcontrol=$script_dir/qcontrol; fi
    shift 2
fi
if [ "$#" -ne 0 ]; then
    printf '%s\n' 'usage: thermal-checkpoint.sh STOP_MC [--fixture SYSFS RUNDIR QCONTROL] [--service STATE_DIR]' >&2
    exit 2
fi

report() {
    printf 'REVIVAL_THERMAL_CHECK %s\n' "$*"
    if [ -n "$service" ]; then
        local uptime rest
        read -r uptime rest </proc/uptime || return 1
        printf 'REVIVAL_THERMAL_CHECK %s uptime_s=%s\n' "$*" "${uptime%%.*}" > "$service/state.new"
        mv -f "$service/state.new" "$service/state"
    fi
}

if [ -n "$service" ]; then
    # The launcher acquires this lock before detaching the worker.
    if ! flock -n 7; then exit 1; fi
fi
exec 9>"$run/revival-ts41x-thermal.lock"
if ! flock -n 9; then
    report pending already-running
    exit 1
fi

if [ "$physical" -eq 1 ] && ! uart1_ready; then
    report pending uart1-unavailable-or-mismapped
    exit 1
fi
if [ ! -x "$qcontrol" ]; then
    report pending qcontrol-unavailable
    exit 1
fi

trap 'report pending stopped; exit 0' HUP INT TERM

thermal_sample() {
    status=missing
    reading=-
    selected=
    for path in "$sys"/class/thermal/thermal_zone[0-9]*; do
        [ -r "$path/type" ] || continue
        IFS= read -r kind <"$path/type" || continue
        [ "$kind" = kirkwood_thermal ] || continue
        if [ -n "$selected" ]; then
            status=ambiguous
            return
        fi
        selected=$path
    done
    [ -n "$selected" ] || return 0
    if ! candidate=$(cat "$selected/temp" 2>/dev/null); then return 0; fi
    case "$candidate" in
        ''|*[!0-9]*|???????*) status=invalid; return 0 ;;
    esac
    if [ "$candidate" -gt 125000 ]; then
        status=invalid
        return
    fi
    reading=$candidate
    status=ok
    if [ "$reading" -ge "$stop" ]; then status=high; fi
}

previous_ok=0
while :; do
    if [ -n "$service" ] && [ -e "$service/stop" ]; then
        report pending stopped
        exit 0
    fi
    # Do not translate a successful host write into fan confirmation.
    request=failed
    # Close the child's inherited lock handle so the supervisor owns its lifetime.
    if timeout -s TERM -k 1 3 "$qcontrol" --direct -c "$profile" fanspeed full 7>&- 9>&-; then
        request=submitted
    fi
    thermal_sample
    if [ "$request:$status" = "submitted:ok" ]; then
        if [ "$previous_ok" -eq 1 ]; then state=observed; else state=pending; fi
        previous_ok=1
    else
        previous_ok=0
        state=pending
    fi
    report "$state" "full-write=$request" "sensor=$status" "mC=$reading"
    sleep "$interval" 7>&- 9>&-
done
