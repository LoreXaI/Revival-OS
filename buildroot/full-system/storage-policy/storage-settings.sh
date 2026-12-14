# Authoritative storage maintenance policy. Only canonical fields reach callers.
storage_policy=/var/lib/revival-state/storage-maintenance
storage_defaults=/usr/lib/revival/storage-defaults.tsv

normalize_storage_settings() {
    LC_ALL=C awk -F '\t' '
        function integer(value, min, max) {
            return value ~ /^(0|[1-9][0-9]{0,2})$/ && value >= min && value <= max
        }
        NR == FNR {
            order[++count]=$1
            allowed[$1]=1
            next
        }
        NF!=2 || !($1 in allowed) || ($1 in fields) { bad=1; next }
        { fields[$1]=$2 }
        END {
            if (bad || FNR!=count || count!=16) exit 1
            for (i=1; i<=count; i++) {
                key=order[i]; value=fields[key]
                if (key ~ /_enabled$/) {
                    if (value!="true" && value!="false") exit 1
                } else if (key ~ /_hour$/) {
                    if (!integer(value, 0, 23)) exit 1
                } else if (key ~ /_day$/) {
                    if (!integer(value, 1, 28)) exit 1
                } else if (key=="smart_short_weekday") {
                    if (!integer(value, 1, 7)) exit 1
                } else if (key=="raid_monitor_seconds") {
                    if (!integer(value, 10, 300)) exit 1
                } else if (key=="capacity_warn_percent") {
                    if (!integer(value, 50, 99)) exit 1
                } else if (key=="smart_minutes") {
                    if (!integer(value, 5, 120) || value%5!=0) exit 1
                } else if (key=="cpu_busy_percent") {
                    if (!integer(value, 10, 95)) exit 1
                } else if (key=="network_busy_mib_s") {
                    if (!integer(value, 1, 64)) exit 1
                } else if (!integer(value, 1, 60)) {
                    exit 1
                }
            }
            for (i=1; i<=count; i++) print order[i] "\t" fields[order[i]]
        }
    ' "$storage_defaults" "$1"
}

storage_policy_source() {
    if [ ! -e "$storage_policy" ] && [ ! -L "$storage_policy" ]; then
        printf '%s\n' "$storage_defaults"
        return
    fi
    /usr/sbin/revival-state require >/dev/null &&
        [ -f "$storage_policy" ] && [ ! -L "$storage_policy" ] &&
        ls -ldn -- "$storage_policy" | awk '
            $1=="-rw-------" && $2==1 && $3==0 && $4==0 && $5>0 && $5<=1024 { valid=1 }
            END { exit !valid }
        ' || return 1
    printf '%s\n' "$storage_policy"
}

read_storage_settings() {
    local source
    source=$(storage_policy_source) || return 1
    normalize_storage_settings "$source"
}

load_storage_settings() {
    storage_settings_values=$(read_storage_settings) || return 1
    set -- $(printf '%s\n' "$storage_settings_values" | cut -f2)
    smart_minutes=$1 raid_monitor_seconds=$2 capacity_warn_percent=$3
    capacity_check_minutes=$4 kernel_check_minutes=$5
    smart_short_enabled=$6 smart_short_weekday=$7 smart_short_hour=$8
    smart_long_enabled=$9 smart_long_day=${10} smart_long_hour=${11}
    raid_check_enabled=${12} raid_check_day=${13} raid_check_hour=${14}
    cpu_busy_percent=${15} network_busy_mib_s=${16}
}
