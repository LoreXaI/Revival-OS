# Use the explicit ATA path so auto-detection cannot wake a resting member.
storage_smart() {
    timeout -k 1 4 smartctl -d sat,16 -n standby,90,91 "$@" 4>&- 8>&- 9>&-
}

# Parse only the result of a command with the standby guard above.
storage_smart_power() {
    local status=$1 output=$2
    # Recognize the canonical final line. Keep the original parser for
    # additional diagnostics, alternate formatting and all uncertain states.
    local lf='
'
    case "$status:${output##*"$lf"}" in
        '0:Device is in ACTIVE or IDLE mode'|'0:Device is in ACTIVE_NV_UP mode'|\
        '0:Device is in IDLE mode'|'0:Device is in IDLE_'[ABC]' mode')
            printf spinning; return 0 ;;
        '90:Device is in STANDBY mode, exit(90)'|'90:Device is in STANDBY_Y mode, exit(90)')
            printf standby; return 0 ;;
    esac
    case "$status" in
        0)
            if printf '%s\n' "$output" | grep -Eq '^Device is in (ACTIVE or IDLE|ACTIVE_NV_UP|IDLE(_[ABC])?) mode$'; then
                printf spinning
                return 0
            fi
            ;;
        90)
            # smartctl can print SLEEP after a failed ATA command. Require
            # a recognized standby response for a verified stopped spindle.
            if printf '%s\n' "$output" | grep -Eq '^Device is in STANDBY(_Y)? mode, exit\(90\)$'; then
                printf standby
                return 0
            fi
            ;;
    esac
    return 1
}

# Only unique kernel WWIDs can link samples across boots. Neither this
# enumeration nor fingerprinting opens the block device.
disk_identities() {
    local disk wwid
    for disk in "$@"; do
        if IFS= read -r wwid 2>/dev/null <"$disk/device/wwid"; then
            printf '%s\t%s\n' "$disk" "$wwid"
        fi
    done | awk -F '\t' '
        NF==2 && length($2)>=12 && length($2)<=128 && $2~/^(naa|eui|t10)\.[A-Za-z0-9_. -]+$/ {
            key[$1]=$2; count[$2]++
        }
        END {for(disk in key) if(count[key[disk]]==1) printf "%s\t%s\n",disk,key[disk]}'
}

disk_identity() {
    local disk=$1 path wwid digest
    while IFS="$identity_separator" read -r path wwid; do
        [ "$path" = "$disk" ] || continue
        digest=$(printf '%s' "$wwid" | sha256sum) || return 1
        printf '%s' "${digest%% *}"
        return
    done <<IDENTITIES
$disk_identifiers
IDENTITIES
    return 1
}

storage_smart_private() {
    [ -f "$1" ] && [ ! -L "$1" ] &&
        ls -ldn -- "$1" | awk -v limit="$2" '
            $1=="-rw-------" && $2==1 && $3==0 && $4==0 && $5<=limit { okay=1 }
            END { exit !okay }'
}

storage_smart_read_failures() {
    local file=$state/storage-events/smart-failed-identities
    [ -f "$file" ] || return 0
    storage_smart_private "$file" 4160 &&
        /usr/sbin/revival-state require >/dev/null 2>&1 || return 0
    awk 'length($0)==64 && /^[0-9a-f]+$/ {print}' "$file"
}

# Called under the sampler lock. Persist transitions only, never the polling
# cadence. The per-boot markers still protect a drive if state is unavailable.
storage_smart_save_failure() {
    local identity=$1 failed=$2 candidate directory=$state/storage-events
    local file=$state/storage-events/smart-failed-identities
    [ -n "$identity" ] && [ -d "$directory" ] && [ ! -L "$directory" ] || return 1
    if [ -e "$file" ] || [ -L "$file" ]; then storage_smart_private "$file" 4160 || return 1; fi
    /usr/sbin/revival-state require >/dev/null 2>&1 || return 1
    ls -ldn -- "$directory" | awk '
        $1=="drwx------" && $3==0 && $4==0 {okay=1} END{exit !okay}' || return 1
    candidate=$(mktemp "$directory/.smart-failed.XXXXXX") || return 1
    if {
        if [ -f "$file" ]; then cat "$file"; fi
        if [ "$failed" = yes ]; then printf '%s\n' "$identity"; fi
    } | awk -v id="$identity" -v failed="$failed" '
        length($0)==64 && /^[0-9a-f]+$/ && ($0!=id || failed=="yes") && !seen[$0]++ {print; count++}
        END {if(count>64) exit 1}' >"$candidate" && mv -f "$candidate" "$file"; then
        return 0
    fi
    rm -f "$candidate"
    return 1
}

storage_smart_input() {
    local history=$1 current=$2 legacy=$run/revival-smart-trends/history.tsv
    if storage_smart_private "$legacy" 32768; then cat "$legacy"; fi
    if storage_smart_private "$history" 65536; then cat "$history"; fi
    if [ -f "$current" ]; then cat "$current"; fi
}

storage_smart_checkpoint() {
    local path=$1 key=$2 epoch=$3 data=$4 candidate
    local previous saved=$state/storage-events/smart-diagnostics.tsv
    # Retain up to 32 UTC days for each of the eight most recently sampled
    # identities. Volatile identities never leave RAM.
    case "$key" in w*) ;; *) return 0 ;; esac
    [ -d "$state/storage-events" ] && [ ! -L "$state/storage-events" ] || return 0
    if [ -e "$saved" ] || [ -L "$saved" ]; then storage_smart_private "$saved" 65536 || return 0; fi
    previous=
    if [ -f "$saved" ]; then
        previous=$(awk -v key="$key" '$1==key && $2>max {max=$2} END {if(max) printf "%.0f",max}' "$saved")
    fi
    [ "$((epoch / 86400))" -gt "$((${previous:-0} / 86400))" ] || return 0
    [ "$(read_attribute "$path")" != "$((epoch / 86400))" ] || return 0
    printf '%s\n' "$((epoch / 86400))" >"$path"
    /usr/sbin/revival-state require >/dev/null 2>&1 || return 0
    ls -ldn -- "$state/storage-events" | awk '
        $1=="drwx------" && $3==0 && $4==0 {okay=1} END{exit !okay}' || return 0
    candidate=$(mktemp "$state/storage-events/.smart-diagnostics.XXXXXX") || return 0
    if {
        if [ -f "$saved" ]; then cat "$saved"; fi
        printf '%s %s %s\n' "$key" "$epoch" "$data"
    } | awk '
        NF==10 && $1~/^w[0-9a-f]+$/ && length($1)==65 && $2~/^[0-9]+$/ {
            for(i=3;i<=10;i++) if($i!="null" && ($i!~/^[0-9]+$/ || length($i)>12)) next
            rows[++count]=$0; id[count]=$1
        }
        END {
            if(NR>512) exit 1
            for(i=count;i>0;i--) {
                key=id[i]
                if(!(key in rank)) rank[key]=++identities
                if(rank[key]<=8 && ++days[key]<=32) keep[i]=1
            }
            for(i=1;i<=count;i++) if(keep[i]) print rows[i]
        }' >"$candidate" && mv -f "$candidate" "$saved"; then
        return 0
    fi
    rm -f "$candidate"
}

storage_smart_trends() {
    local role=$1 identity=$2 metrics=$3 epoch history current previous last stamp rest
    epoch=$(date +%s)
    case "$epoch" in ''|*[!0-9]*) return 1 ;; esac
    [ "${#epoch}" -le 10 ] && [ "$epoch" -ge 1577836800 ] && [ "$epoch" -le 4102444800 ] || return 1
    history=$state/storage-events/smart-diagnostics.tsv
    current=$runtime/diagnostic-recent-$role
    # History may continue across a slot move with a persistent identity.
    # Equal samples refresh age in the diagnostic cache instead of appending to the ring.
    previous=
    if [ -f "$current" ]; then
        read -r previous stamp rest <<HISTORY
$(tail -n 1 "$current")
HISTORY
        if [ "$previous" != "$identity" ] || [ "$stamp" -gt "$epoch" ]; then
            rm -f "$current"
        fi
    fi
    {
        storage_smart_input "$history" "$current"
    } | sort -k2,2n | awk -v now="$epoch" -v identity="$identity" -v metrics="$metrics" \
        -f /usr/lib/revival/storage-smart-history.awk || return 1
    # Use the per-boot recent ring for intra-day changes. Keep the durable
    # samples separate and infrequent to bound writes on the system device.
    case "$metrics" in null\ null\ null\ null\ null\ null\ null\ null) return 0 ;; esac
    if [ "$previous" != "$identity" ] || [ "${rest#* }" != "${metrics#* }" ]; then
        last=$(mktemp "$runtime/.diagnostic-history.XXXXXX") || return 0
        if {
            if [ -f "$current" ]; then tail -n 31 "$current"; fi
            printf '%s %s %s\n' "$identity" "$epoch" "$metrics"
        } >"$last" && mv -f "$last" "$current"; then :; else rm -f "$last"; fi
    fi
    storage_smart_checkpoint "$runtime/diagnostic-save-$identity" "$identity" "$epoch" "$metrics"
}
