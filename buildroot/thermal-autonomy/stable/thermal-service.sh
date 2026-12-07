#!/bin/sh
# Fan-only worker and storage startup readiness check.
set -eu
umask 077

run=/run
fixture=
checkpoint=/usr/libexec/revival/thermal/thermal-checkpoint.sh
if [ "${1:-}" = --fixture ] && [ "$#" -ge 6 ]; then
    fixture=$2
    run=$3
    qcontrol=$4
    checkpoint=$5
    shift 5
fi

mode=${3:-fan-only}
case "${1:-}:$#" in
    start:2|start:3)
        threshold=$2
        case "$mode" in fan-only|observe|indicators|adaptive) ;; *) exit 2 ;; esac
        ;;
    stop:1|status:1|ready:1|chassis:1) ;;
    *)
        printf '%s\n' 'usage: revival-thermal start STOP_MC [fan-only|observe|indicators|adaptive] | stop | status | ready | chassis' >&2
        exit 2
        ;;
esac
action=$1
if [ "$action" = start ]; then
    "$checkpoint" --validate-threshold "$threshold"
fi
for command in flock setsid timeout; do
    command -v "$command" >/dev/null || {
        printf 'Thermal service unavailable, missing %s\n' "$command" >&2
        exit 1
    }
done

runtime=$run/revival-thermal
[ ! -L "$runtime" ] || exit 1
if [ "$action" != ready ]; then
    mkdir -p "$runtime"
    exec 8>"$runtime/manage.lock"
    flock 8
fi

lock_held() (
    [ -f "$1" ] && [ ! -L "$1" ] || exit 1
    exec 6<"$1" || exit 1
    ! flock -nx 6
)

running() {
    lock_held "$runtime/worker.lock"
}

show() {
    if [ -r "$runtime/state" ]; then
        cat "$runtime/state"
    else
        printf '%s\n' 'REVIVAL_THERMAL_CHECK pending waiting-for-first-sample'
    fi
}

clear_state() {
    rm -f "$runtime/state" "$runtime/state.new" "$runtime/stop" "$runtime/threshold" \
        "$runtime/chassis" "$runtime/chassis.new" "$runtime/chassis-mode"
}

ready() {
    local limit
    if ! running || [ -e "$runtime/stop" ] || ! lock_held "$run/revival-ts41x-thermal.lock"; then
        printf '%s\n' 'REVIVAL_THERMAL_READY pending worker-unavailable' >&2
        return 1
    fi
    if [ -z "$fixture" ] && ! "$checkpoint" --check-uart; then
        printf '%s\n' 'REVIVAL_THERMAL_READY pending uart1-unavailable-or-mismapped' >&2
        return 1
    fi
    if [ -r "$runtime/state" ] && IFS= read -r limit < "$runtime/threshold" &&
        awk -v limit="$limit" '
            FILENAME != "/proc/uptime" {
                base=(NF==6 && $3=="full-write=submitted")
                adaptive=(NF==7 && $3=="fan-write=submitted" && $6~/^level=(low|medium|high|full)$/)
                if (FNR==1 && (base || adaptive) && $1=="REVIVAL_THERMAL_CHECK" && $2=="observed" &&
                    $4=="sensor=ok" && $5~/^mC=[0-9]+$/ && $NF~/^uptime_s=[0-9]+$/) {
                    temp=substr($5,4)+0
                    stamp=substr($NF,10)+0
                    observed=1
                } else observed=0
                next
            }
            FNR==1 && $1~/^[0-9]+\.[0-9]+$/ { now=int($1); clock=1 }
            END {
                age=now-stamp
                if (!observed || !clock || limit!~/^[0-9]+$/ || limit<1 || limit>125000 ||
                    temp>=limit || age<0 || age>15) exit 1
                printf "REVIVAL_THERMAL_READY mC=%d age_s=%d\n", temp, age
            }
        ' "$runtime/state" /proc/uptime; then
        return 0
    fi
    printf '%s\n' 'REVIVAL_THERMAL_READY pending stale-or-unhealthy-observation' >&2
    return 1
}

case "$action" in
    start)
        if running; then
            if [ -e "$runtime/stop" ]; then
                printf '%s\n' 'REVIVAL_THERMAL_CHECK pending stopping' >&2
                exit 1
            fi
            if ! IFS= read -r current < "$runtime/threshold" || [ "$current" -ne "$threshold" ]; then
                printf '%s\n' 'REVIVAL_THERMAL_CHECK pending different-threshold-already-running' >&2
                exit 1
            fi
            if ! IFS= read -r current < "$runtime/chassis-mode" || [ "$current" != "$mode" ]; then
                printf '%s\n' 'REVIVAL_THERMAL_CHECK pending different-chassis-mode-already-running' >&2
                exit 1
            fi
            show
            exit 0
        fi
        if lock_held "$run/revival-ts41x-thermal.lock"; then
            printf '%s\n' 'REVIVAL_THERMAL_CHECK pending actuator-busy' >&2
            exit 1
        fi
        clear_state
        printf '%s\n' "$threshold" > "$runtime/threshold"
        printf '%s\n' "$mode" > "$runtime/chassis-mode"
        set -- "$threshold" --service "$runtime"
        if [ -n "$fixture" ]; then
            set -- "$threshold" --fixture "$fixture" "$run" "$qcontrol" --service "$runtime"
        fi
        exec 7>"$runtime/worker.lock"
        flock -n 7
        if [ "$mode" = adaptive ]; then
            folder=${checkpoint%/*}
            setsid sh "$folder/fan-guardian.sh" "$run" "${qcontrol:-$folder/qcontrol}" "$folder/qcontrol-fan.lua" \
                "$checkpoint" "$@" </dev/null >/dev/null 2>&1 8>&- &
        else
            setsid "$checkpoint" "$@" </dev/null >/dev/null 2>&1 8>&- &
        fi
        exec 7>&-
        for elapsed in 1 2 3 4 5 6 7 8; do
            if [ -r "$runtime/state" ]; then
                IFS= read -r state < "$runtime/state"
                case "$state" in
                    *' full-write='*|*' fan-write='*)
                        printf '%s\n' "$state"
                        if running; then exit 0; fi
                        exit 1
                        ;;
                    *) printf '%s\n' "$state" >&2; exit 1 ;;
                esac
            fi
            sleep 1
        done
        : > "$runtime/stop"
        printf '%s\n' 'REVIVAL_THERMAL_CHECK pending startup-timeout' >&2
        exit 1
        ;;
    stop)
        if running; then
            : > "$runtime/stop"
            for elapsed in 1 2 3 4 5 6 7 8 9 10; do
                if ! running; then break; fi
                sleep 1
            done
            if running; then
                printf '%s\n' 'REVIVAL_THERMAL_CHECK pending stop-timeout' >&2
                exit 1
            fi
        fi
        clear_state
        printf '%s\n' 'REVIVAL_THERMAL_CHECK pending stopped'
        ;;
    status)
        if ! running; then
            printf '%s\n' 'REVIVAL_THERMAL_CHECK pending stopped'
            exit 1
        fi
        if [ -e "$runtime/stop" ]; then
            printf '%s\n' 'REVIVAL_THERMAL_CHECK pending stopping'
            exit 1
        fi
        show
        ;;
    ready) ready ;;
    chassis)
        running && [ ! -e "$runtime/stop" ] && [ -r "$runtime/chassis" ] || exit 1
        awk '
            FILENAME != "/proc/uptime" && FNR==1 && NF==7 && $1=="REVIVAL_PIC_EVENT" &&
                $7~/^uptime_s=[0-9]+$/ {sample=$0; stamp=substr($7,10)+0}
            FILENAME == "/proc/uptime" && FNR==1 && $1~/^[0-9]+\.[0-9]+$/ {now=int($1)}
            END {
                if (!sample || !now || stamp>now || now-stamp>15) exit 1
                print sample
            }
        ' "$runtime/chassis" /proc/uptime
        ;;
esac
