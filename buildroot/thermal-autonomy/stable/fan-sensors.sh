# The caller supplies sys, dev and md.
# Only for ordinary text attributes with one nonempty, LF-terminated value.
# Keep cat for rdN/state and sync_action: SYSFS_PREALLOC runs show() on
# every read, and a shell may read individual bytes from different states.
# Keep whitespace and reject a second line, including an unterminated tail.
fan_attribute_is() {
    local value tail=
    {
        IFS= read -r value && [ -n "$value" ] && [ "$value" = "$2" ] &&
            ! IFS= read -r tail && [ -z "$tail" ]
    } 2>/dev/null <"$1"
}

# The caller owns a local disk. Keep the canonical ATA path and compare
# directory identities after checking the exact partition name and number.
fan_disk_path() {
    local role=$1 part
    [ "$(cat "$md/rd$role/state")" = in_sync ] || return 1
    part=$(readlink -f "$md/rd$role/block") || return 1
    case "$part" in
        */usb[0-9]*/*) return 1 ;;
        "$sys"/devices/*/ata[0-9]*/*/block/sd*/sd*3) ;;
        *) return 1 ;;
    esac
    disk=${part%/*}
    [ "${part##*/}" = "${disk##*/}3" ] && fan_attribute_is "$part/partition" 3 &&
        fan_attribute_is "$disk/queue/rotational" 1 && [ "$sys/block/${disk##*/}" -ef "$disk" ] || return 1
    if [ "$production" -eq 1 ]; then
        [ -b "$dev/${disk##*/}" ] && [ ! -L "$dev/${disk##*/}" ] || return 1
    fi
}

# Used by the explicit manual fan trial. The adaptive service uses RAM telemetry.
fan_disk_temp() {
    local role=$1 allow_standby=${2:-no} disk
    fan_disk_path "$role" || return 1
    local output status=0
    output=$(timeout -s TERM -k 1 4 smartctl -d sat,16 -n standby,90,91 -H -A "$dev/${disk##*/}" 8>&- 9>&-) ||
        status=$?
    if [ "$status" = 90 ] && [ "$allow_standby" = yes ] &&
        printf '%s\n' "$output" | grep -Eq '^Device is in STANDBY(_Y)? mode, exit\(90\)'; then
        printf '%s\n' standby
        return
    fi
    [ "$status" = 0 ] || return 1
    printf '%s\n' "$output" | awk '
        /^SMART overall-health self-assessment test result: PASSED$/ {healthy=1}
        $1==194 && $10~/^[0-9]+$/ && $10>0 && $10<=100 {count++; temperature=$10}
        END {if (!healthy || count!=1) exit 1; print temperature}
    '
}

fan_raid_healthy() {
    fan_attribute_is "$md/level" raid1 && fan_attribute_is "$md/raid_disks" 2 &&
        fan_attribute_is "$md/degraded" 0 && [ "$(cat "$md/sync_action")" = idle ]
}

fan_disk_pair() {
    fan_raid_healthy || return 1
    hdd0=$(fan_disk_temp 0 "${1:-no}") && hdd1=$(fan_disk_temp 1 "${1:-no}")
}

# Reject an unusable pair from the RAM snapshot before any sysfs work.
# A usable value still requires both role and generation checks below.
fan_cached_value() {
    local power=$1 temperature=$2 sampled=$3 now=$4 quiet_until=$5
    case "$temperature" in ''|*[!0-9]*|????*) temperature= ;; esac
    if [ -n "$temperature" ] && { [ "$temperature" -lt 1 ] || [ "$temperature" -gt 100 ]; }; then
        temperature=
    fi
    case "$power" in
        standby)
            # Keep verified warmth after the disk stops. An unknown resting
            # temperature still keeps the fan at least at medium.
            cached=${temperature:-30}
            ;;
        spinning)
            # The sampler publishes canonical decimal uptime. A leading
            # zero would select octal in ash and 08 could abort the worker.
            case "$sampled" in ''|0?*|*[!0-9]*|????????????*) return 1 ;; esac
            [ -n "$temperature" ] && [ "$now" -ge "$sampled" ] || return 1
            if [ "$((now - sampled))" -le 300 ]; then
                cached=$temperature
            else
                # The sampler vouches for a quiet disk until its native timer
                # should have expired. Keep age provenance for the fan policy.
                case "$quiet_until" in ''|0?*|*[!0-9]*|????????????*) return 1 ;; esac
                [ "$now" -lt "$quiet_until" ] || return 1
                cached=quiet:$temperature
            fi
            ;;
        *) return 1 ;;
    esac
}

fan_cached_identity() {
    local disk
    fan_disk_path "$1" && [ "$2" = "${disk##*/}" ] &&
        fan_attribute_is "$disk/diskseq" "$3"
}

fan_cached_pair() {
    local now=$1 stamp extra0 extra1 role0 name0 id0 power0 temp0 stamp0
    local role1 name1 id1 power1 temp1 stamp1 quiet0 quiet1 cached first tail=
    {
        read -r stamp &&
            read -r role0 name0 id0 power0 temp0 stamp0 quiet0 extra0 &&
            read -r role1 name1 id1 power1 temp1 stamp1 quiet1 extra1 &&
            [ "$role0:$role1:$extra0:$extra1" = 0:1:: ] &&
            ! IFS= read -r tail && [ -z "$tail" ] || return 1
    } <"$run/revival-storage-health/thermal" 2>/dev/null || return 1
    case "$stamp" in ''|0?*|*[!0-9]*|????????????*) return 1 ;; esac
    [ "$now" -ge "$stamp" ] && [ "$((now - stamp))" -le 75 ] || return 1
    fan_cached_value "$power0" "$temp0" "$stamp0" "$now" "$quiet0" || return 1
    first=$cached
    fan_cached_value "$power1" "$temp1" "$stamp1" "$now" "$quiet1" || return 1
    fan_cached_identity 0 "$name0" "$id0" && fan_cached_identity 1 "$name1" "$id1" || return 1
    hdd0=$first hdd1=$cached
}
