# The controller supplies a fresh SoC reading. HDD entries can be current,
# marked quiet with the last verified temperature, or empty when unavailable.
# SoC is in millidegrees Celsius and disk temperatures are in degrees Celsius.
fan_curve_configure() {
    [ "$#" -eq 8 ] || return 1
    local temperature
    for temperature do
        case "$temperature" in [1-9]|[1-9][0-9]) ;; *) return 1 ;; esac
    done
    [ "$1" -lt "$3" ] && [ "$3" -lt "$5" ] && [ "$5" -lt "$7" ] && [ "$7" -le 50 ] &&
        [ "$2" -lt "$4" ] && [ "$4" -lt "$6" ] && [ "$6" -lt "$8" ] && [ "$8" -le 40 ] || return 1
    fan_low_soc=$1 fan_low_hdd=$2 fan_medium_soc=$3 fan_medium_hdd=$4
    fan_high_soc=$5 fan_high_hdd=$6 fan_full_soc=$7 fan_full_hdd=$8
}

fan_curve_default() { fan_curve_configure 35 27 38 30 44 35 50 40; }

fan_curve_values() {
    printf '%s %s %s %s %s %s %s %s\n' \
        "$fan_low_soc" "$fan_low_hdd" "$fan_medium_soc" "$fan_medium_hdd" \
        "$fan_high_soc" "$fan_high_hdd" "$fan_full_soc" "$fan_full_hdd"
}

fan_curve_read() {
    local path=$1 a b c d e f g h extra
    if [ ! -e "$path" ] && [ ! -L "$path" ]; then return 0; fi
    [ -f "$path" ] && [ ! -L "$path" ] &&
        ls -ldn -- "$path" | awk '$1=="-rw-------" && $2==1 && $3==0 && $4==0 && $5<=24 {ok=1} END {exit !ok}' || return 1
    IFS=' ' read -r a b c d e f g h extra < "$path" && [ -z "$extra" ] &&
        printf '%s %s %s %s %s %s %s %s\n' "$a" "$b" "$c" "$d" "$e" "$f" "$g" "$h" | cmp -s - "$path" &&
        fan_curve_configure "$a" "$b" "$c" "$d" "$e" "$f" "$g" "$h"
}

fan_curve_default

fan_target() {
    local current=$1 soc=$2 disk0=$3 disk1=$4 pic=${5:-unknown} quiet=no measurement
    case "$disk0" in quiet:*) disk0=${disk0#quiet:}; quiet=yes ;; esac
    case "$disk1" in quiet:*) disk1=${disk1#quiet:}; quiet=yes ;; esac
    for measurement in "$soc" "$disk0" "$disk1"; do
        case "$measurement" in ''|*[!0-9]*|???????*) printf '%s\n' full; return ;; esac
    done
    if [ "$soc" -le 0 ] || [ "$disk0" -le 0 ] || [ "$disk1" -le 0 ] ||
        [ "$soc" -ge "$((fan_full_soc * 1000))" ] ||
        [ "$disk0" -ge "$fan_full_hdd" ] || [ "$disk1" -ge "$fan_full_hdd" ]; then
        printf '%s\n' full
    elif [ "$quiet" = yes ] && { [ "$pic" != normal ] || [ "$soc" -ge "$((fan_high_soc * 1000))" ] ||
        [ "$disk0" -ge "$fan_high_hdd" ] || [ "$disk1" -ge "$fan_high_hdd" ]; }; then
        printf '%s\n' full
    elif [ "$current" = full ]; then
        if [ "$soc" -le "$(((fan_full_soc - 4) * 1000))" ] &&
            [ "$disk0" -le "$((fan_full_hdd - 3))" ] && [ "$disk1" -le "$((fan_full_hdd - 3))" ]; then
            printf '%s\n' high
        else
            printf '%s\n' full
        fi
    elif [ "$soc" -ge "$((fan_high_soc * 1000))" ] ||
        [ "$disk0" -ge "$fan_high_hdd" ] || [ "$disk1" -ge "$fan_high_hdd" ]; then
        printf '%s\n' high
    elif [ "$current" = high ]; then
        if [ "$soc" -le "$(((fan_high_soc - 3) * 1000))" ] &&
            [ "$disk0" -le "$((fan_high_hdd - 2))" ] && [ "$disk1" -le "$((fan_high_hdd - 2))" ]; then
            printf '%s\n' medium
        else
            printf '%s\n' high
        fi
    elif [ "$quiet" = yes ]; then
        printf '%s\n' medium
    elif [ "$soc" -le "$((fan_low_soc * 1000))" ] &&
        [ "$disk0" -le "$fan_low_hdd" ] && [ "$disk1" -le "$fan_low_hdd" ]; then
        printf '%s\n' low
    elif [ "$current" = low ] && [ "$soc" -lt "$((fan_medium_soc * 1000))" ] &&
        [ "$disk0" -lt "$fan_medium_hdd" ] && [ "$disk1" -lt "$fan_medium_hdd" ]; then
        printf '%s\n' low
    else
        printf '%s\n' medium
    fi
}

fan_update_level() {
    local target=$1 now=$2
    case "$fan_level:$target" in
        full:high|high:medium|medium:low)
            if [ "$fan_pending" != "$target" ]; then
                fan_pending=$target
                fan_since=$now
            elif [ "$((now - fan_since))" -ge 60 ]; then
                fan_level=$target
                fan_pending=
            fi
            ;;
        *) fan_level=$target; fan_pending= ;;
    esac
}
