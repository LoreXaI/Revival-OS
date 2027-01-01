#!/bin/sh
# Foreground checkpoint. The default profile keeps the fan at full speed.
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
mode=fan-only
if [ -n "$service" ] && [ -r "$service/chassis-mode" ]; then
    IFS= read -r mode < "$service/chassis-mode"
fi
chassis_qcontrol=$qcontrol
power_supported=0
power_last=-3
power_pid=
storage_indicator=0
alert_active=0
last_alert_pulse=-15
alert_cache=/usr/lib/revival/storage-alert-cache.sh
if [ "$physical" -eq 0 ]; then
    alert_cache=$script_dir/../../full-system/storage-events/storage-alert-cache.sh
fi
case "$mode" in
    adaptive|indicators)
        if [ -r "$alert_cache" ]; then
            . "$alert_cache"
            storage_indicator=1
        fi
        ;;
esac
if [ "$physical" -eq 1 ]; then
    chassis_qcontrol=$script_dir/qcontrol-chassis
    if [ ! -x "$chassis_qcontrol" ]; then
        mode=fan-only
    elif [ -n "$service" ] && [ -x /usr/sbin/revival-orderly-power ]; then
        case "$(uname -r)" in
            6.12.119-lcd-lab-revival-direct-services|6.12.119-lcd-net-revival-direct-services) power_supported=1 ;;
        esac
    fi
fi
fan_level=full fan_pending= fan_since=0
hdd0= hdd1= next_disk=0 next_disk_cache=0
if [ "$mode" = adaptive ]; then
    production=$physical
    dev=/dev
    md=$sys/class/block/md0/md
    . "$script_dir/fan-sensors.sh"
    . "$script_dir/fan-policy.sh"
    if [ "$physical" -eq 1 ] && ! fan_curve_read /var/lib/revival-state/chassis-fan-thresholds; then
        printf '%s\n' 'Revival fan thresholds invalid. Using the full-speed profile.' >&2
        mode=fan-only
    fi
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

submit_fan() {
    # An in-flight actuator must still own the PIC if the worker exits.
    timeout -s TERM -k 1 3 "$qcontrol" --direct -c "$profile" fanspeed full 7>&-
}

power_request() {
    local count=${1##* power=} now=$2 line
    case "$1:$count" in
        'REVIVAL_PIC_EVENT read=sampled '*:0|'REVIVAL_PIC_EVENT read=failed '*:*) return ;;
    esac
    [ ! -e "$service/stop" ] && [ "$((now - power_last))" -ge 3 ] || return 0
    if [ -n "$power_pid" ] && kill -0 "$power_pid" 2>/dev/null; then return 0; fi
    if [ -r "$run/revival-orderly-power/status" ]; then
        IFS= read -r line <"$run/revival-orderly-power/status" || return 0
        case "$line" in
            'REVIVAL_POWER phase=idle'|'REVIVAL_POWER phase=error '*) ;;
            *) return 0 ;;
        esac
    fi
    power_last=$now
    /usr/sbin/revival-orderly-power poweroff 7>&- 9>&- </dev/null >"$run/revival-orderly-power.pic.log" 2>&1 &
    power_pid=$!
}

sample_chassis() {
    local result observed indicator wait=3 requested=$signal now rest
    if [ "$storage_indicator" -eq 1 ] && storage_alert_read &&
        [ "$alert_severity" != info ] && read -r now rest </proc/uptime &&
        storage_alert_visible "${now%%.*}"; then
        now=${now%%.*}
        alert_active=1
        # A local cooling or fan warning takes precedence over an unrelated
        # storage episode. The shared fan/heat alerts use the episode ID.
        if [ "$signal" != alarm ] || [ "$alert_code" = fan-fault ] || [ "$alert_code" = heat ]; then
            if [ "$previous_indicator" = fault ]; then requested=keep; else requested=fault; fi
            if [ "$((now - alert_stamp))" -le 330 ] && [ "$((now - last_alert_pulse))" -ge 15 ] &&
                ! storage_alert_seen alert-acknowledged && ! storage_alert_seen alert-signaled &&
                storage_alert_record alert-signaled 0600; then
                requested=alarm
                last_alert_pulse=$now
            fi
        fi
    elif [ "$alert_active" -eq 1 ] && [ "$signal" = keep ] && [ "${status:-missing}" = ok ] &&
        [ "$pic_fan" != fault ]; then
        requested=ok
    fi
    if [ "${1:-full}" = full ]; then set -- "$requested"; else set -- "$requested" "$1"; fi
    if [ "$watch_power" -eq 1 ]; then
        set -- "$@" watch
        wait=6
    fi
    if ! result=$(timeout -s TERM -k 1 "$wait" "$chassis_qcontrol" --direct -c "$profile" chassis-poll "$@" 7>&-); then
        [ ! -e "$service/stop" ] || return 1
        rm -f "$service/chassis"
        fan_level=full fan_pending=
        submit_fan
        return
    fi
    [ ! -e "$service/stop" ] || return 1

    # A successful serial write is only transport evidence. Report the
    # PIC sample and its age separately from the storage readiness contract.
    if { [ "$result" = 'REVIVAL_PIC_EVENT read=sampled indicator=unchanged fan=normal power=0' ] ||
         [ "$result" = 'REVIVAL_PIC_EVENT read=sampled indicator=unchanged fan=unknown power=0' ]; } &&
        observed=$result || observed=$(printf '%s\n' "$result" | awk '
        NR==1 && NF==5 && $1=="REVIVAL_PIC_EVENT" &&
        $2~/^read=(sampled|failed)$/ && $3~/^indicator=(unchanged|submitted|failed)$/ &&
        $4~/^fan=(unknown|normal|fault)$/ && $5~/^power=[0-9]+$/ {print; valid=1}
        END {exit !(NR==1 && valid)}
    '); then
        case "$observed" in
            *'read=sampled '*)
                if [ "$watch_power" -eq 1 ]; then pause=0; fi
                case "$observed" in
                    *' fan=fault '*) pic_fan=fault ;;
                    *' fan=normal '*) pic_fan=normal ;;
                esac
                ;;
        esac
        read -r uptime _ </proc/uptime
        printf '%s fan_last=%s uptime_s=%s\n' "$observed" "$pic_fan" "${uptime%%.*}" > "$service/chassis.new"
        mv -f "$service/chassis.new" "$service/chassis"
        if [ "$watch_power" -eq 1 ]; then power_request "$observed" "${uptime%%.*}"; fi
        case "$observed" in
            *' indicator=submitted '*) indicator=$requested ;;
            *) indicator=keep ;;
        esac
        case "$indicator" in
            alarm|fault) previous_indicator=fault ;;
            ok) previous_indicator=ok; alert_active=0 ;;
        esac
        if [ "$mode" = adaptive ]; then
            case "$observed:$pic_fan" in
                *' read=failed '*|*:fault)
                    fan_level=full fan_pending=
                    submit_fan
                    return
                    ;;
            esac
        fi
    else
        rm -f "$service/chassis"
        if [ "$mode" = adaptive ]; then
            fan_level=full fan_pending=
            submit_fan
            return
        fi
    fi
}

adaptive_sample() {
    local uptime now target
    read -r uptime _ </proc/uptime
    now=${uptime%%.*}
    thermal_sample
    if [ "$now" -ge "$next_disk" ]; then
        # A slow ATA transaction must not delay the SoC or PIC safety path.
        if [ "$production" -eq 1 ] && [ -x /usr/sbin/revival-storage-health-c ]; then
            /usr/sbin/revival-storage-health-c thermal 7>&- 9>&- </dev/null >/dev/null 2>&1 &
        fi
        next_disk=$((now + 30))
    fi
    if [ "$status" != ok ] || [ "$pic_fan" = fault ] || [ ! -s "$run/revival-raid-write.owner" ] || ! fan_raid_healthy; then
        hdd0= hdd1= next_disk_cache=0
    else
        if [ "$now" -ge "$next_disk_cache" ]; then
            if ! fan_cached_pair "$now"; then hdd0= hdd1=; fi
            next_disk_cache=$((now + 5))
        fi
    fi
    target=$(fan_target "$fan_level" "$reading" "$hdd0" "$hdd1" "$pic_fan")
    local protection
    if [ -r "$run/revival-storage-protection/cooling" ] &&
        IFS= read -r protection < "$run/revival-storage-protection/cooling" && [ "$protection" = full ]; then
        target=full
    fi
    fan_update_level "$target" "$now"
    sample_chassis "$fan_level"
}

previous_ok=0
signal=keep
pic_fan=unknown
previous_indicator=keep
alarm_requested=0
while :; do
    if [ -n "$service" ] && [ -e "$service/stop" ]; then
        report pending stopped
        exit 0
    fi
    # Do not translate a successful host write into fan confirmation.
    request=failed
    watch_power=0
    pause=$interval
    if [ "$power_supported" -eq 1 ] &&
        [ "$(cat "$run/revival-lcd/stage" 2>/dev/null)" = ready ]; then
        watch_power=1
        pause=1
    fi
    # Actuator calls retain the PIC lock until their transaction ends.
    case "$mode" in
        adaptive)
            if adaptive_sample; then request=submitted; fi
            ;;
        observe|indicators)
            if sample_chassis; then request=submitted; fi
            ;;
        *)
            if [ "$watch_power" -eq 1 ]; then
                if sample_chassis; then request=submitted; fi
            elif submit_fan; then request=submitted; fi
            ;;
    esac
    if [ -n "$service" ] && [ -e "$service/stop" ]; then continue; fi
    if [ "$mode" != adaptive ]; then thermal_sample; fi
    signal=keep
    if [ "$mode" = indicators ]; then
        if [ "$request:$status" != submitted:ok ] || [ "$pic_fan" = fault ]; then
            if [ "$alarm_requested" -eq 0 ]; then
                signal=alarm
                alarm_requested=1
            elif [ "$previous_indicator" != fault ]; then
                signal=fault
            fi
        elif [ "$pic_fan" = normal ]; then
            alarm_requested=0
            if [ "$previous_indicator" != ok ]; then signal=ok; fi
        fi
    fi
    if [ "$request:$status" = "submitted:ok" ] && [ "$pic_fan" != fault ]; then
        if [ "$previous_ok" -eq 1 ]; then state=observed; else state=pending; fi
        previous_ok=1
    else
        previous_ok=0
        state=pending
    fi
    if [ "$mode" = adaptive ]; then
        report "$state" "fan-write=$request" "sensor=$status" "mC=$reading" "level=$fan_level"
    else
        report "$state" "full-write=$request" "sensor=$status" "mC=$reading"
    fi
    if [ "$pause" -gt 0 ]; then sleep "$pause" 7>&- 9>&-; fi
done
