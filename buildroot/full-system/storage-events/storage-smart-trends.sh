#!/bin/sh
# Trend samples use only the already checked SMART cache and cached sysfs WWID.
trends=$run/revival-smart-trends
trend_history=$trends/history.tsv
trend_parent=$state/storage-events
trend_saved=$trend_parent/smart-trends.tsv

trend_identity() {
    local disk=$1 sequence=$2 wwid digest
    # The kernel exposes this ID from its cached SCSI VPD page.
    wwid=$(read_attribute "$disk/device/wwid")
    case "$wwid" in naa.*|eui.*|t10.*)
        if printf '%s\n' "$wwid" | grep -Eq '^(naa|eui|t10)\.[A-Za-z0-9_. -]{8,124}$'; then
            digest=$(printf '%s' "$wwid" | sha256sum) || return 1
            printf 'w%s\n' "${digest%% *}"
            return
        fi ;;
    esac
    printf 'v%s\n' "$sequence"
}

trend_state() {
    /usr/sbin/revival-state require >/dev/null 2>&1 &&
        [ -d "$trend_parent" ] && [ ! -L "$trend_parent" ] &&
        ls -ldn -- "$trend_parent" | awk '$1=="drwx------" && $3==0 && $4==0 {ok=1} END {exit !ok}'
}

trend_trim() {
    # Retain 32 points for each of the eight most recently sampled IDs.
    awk '
        function metric(v) {return v=="null" || (length(v)<=12 && v~/^(0|[1-9][0-9]*)$/)}
        NF!=6 || !(($1~/^w[0-9a-f]+$/ && length($1)==65) ||
                   ($1~/^v[0-9]+$/ && length($1)<=21)) ||
        $2!~/^[0-9]+$/ || $2<1577836800 || $2>4102444800 ||
        !metric($3) || !metric($4) || !metric($5) || !metric($6) {bad=1; next}
        !seen[$1 ":" int($2/86400)]++ {line[++count]=$0; ids[count]=$1}
        END {
            if (bad || NR>520) exit 1
            for (i=count; i>0; i--) {
                id=ids[i]
                if (!(id in rank)) rank[id]=++identities
                if (rank[id]<=8 && ++points[id]<=32) keep[i]=1
            }
            for (i=1;i<=count;i++) if (keep[i]) print line[i]
        }'
}

trend_open() {
    if [ ! -e "$trends" ] && [ ! -L "$trends" ]; then
        mkdir -m 0755 "$trends" || return 1
    fi
    [ -d "$trends" ] && [ ! -L "$trends" ] &&
        ls -ldn -- "$trends" | awk '$1=="drwxr-xr-x" && $3==0 && $4==0 {ok=1} END {exit !ok}' || return 1
    if [ ! -e "$trend_history" ] && [ ! -L "$trend_history" ]; then : >"$trend_history"; fi
    private_file "$trend_history" 32768 || return 1
    if [ ! -e "$trends/loaded" ] && trend_state; then
        if [ ! -e "$trend_saved" ] && [ ! -L "$trend_saved" ]; then
            : >"$trends/loaded"
        elif private_file "$trend_saved" 32768; then
            local temporary
            temporary=$(mktemp "$trends/.history.XXXXXX") || return 1
            if cat "$trend_saved" "$trend_history" | trend_trim >"$temporary" &&
                mv -f -- "$temporary" "$trend_history"; then
                : >"$trends/loaded"
            else
                rm -f -- "$temporary"
            fi
        fi
    fi
}

trend_record() {
    local role=$1 identity=$2 sampled=$3 temperature=$4 reallocated=$5 pending=$6 uncorrectable=$7
    [ "$temperature:$reallocated:$pending:$uncorrectable" != null:null:null:null ] || return 0
    case "$temperature" in null) ;; ''|*[!0-9]*) return 0 ;; *) [ "${#temperature}" -le 3 ] && [ "$temperature" -le 125 ] || return 0 ;; esac
    local value current=$trends/latest-$role previous now stamp day last temporary
    for value in "$temperature" "$reallocated" "$pending" "$uncorrectable"; do
        case "$value" in 0|null) ;; ''|0*|*[!0-9]*) return 0 ;; esac
    done
    previous=$(read_attribute "$current")
    case "$previous" in "$identity $sampled "*) return 0 ;; esac
    now=$(date +%s)
    case "$now" in ''|*[!0-9]*) return 0 ;; esac
    [ "${#now}" -le 10 ] && [ "$now" -ge 1577836800 ] && [ "$now" -le 4102444800 ] || return 0
    stamp=$((now - (uptime - sampled)))
    [ "$stamp" -ge 1577836800 ] || return 0
    atomic_line "$current" "$identity" "$sampled" "$stamp" "$temperature" "$reallocated" "$pending" "$uncorrectable" || return 0
    day=$((stamp / 86400))
    last=$(awk -v id="$identity" '$1==id && $2>maximum {maximum=$2} END{printf "%.0f\n",maximum+0}' "$trend_history") || return 0
    [ "$day" -gt "$((last / 86400))" ] || return 0
    temporary=$(mktemp "$trends/.history.XXXXXX") || return 0
    if { cat "$trend_history"; printf '%s %s %s %s %s %s\n' \
        "$identity" "$stamp" "$temperature" "$reallocated" "$pending" "$uncorrectable"; } |
        trend_trim >"$temporary" && mv -f -- "$temporary" "$trend_history"; then
        case "$identity" in w*) : >"$trends/dirty" ;; esac
    else
        rm -f -- "$temporary"
    fi
}

trend_flush() {
    [ -f "$trends/dirty" ] && [ -f "$trends/loaded" ] || return 0
    local last temporary
    last=$(read_attribute "$trends/write-attempt")
    case "$last" in ''|*[!0-9]*) last=0 ;; esac
    if [ "$last" -ne 0 ] && [ "$((uptime - last))" -lt 21600 ]; then return 0; fi
    atomic_line "$trends/write-attempt" "$uptime" || return 0
    trend_state || return 0
    if { [ -e "$trend_saved" ] || [ -L "$trend_saved" ]; } && ! private_file "$trend_saved" 32768; then return 0; fi
    temporary=$(mktemp "$trend_parent/.smart-trends.XXXXXX") || return 0
    if awk '$1~/^w/' "$trend_history" >"$temporary" && mv -f -- "$temporary" "$trend_saved"; then
        rm -f -- "$trends/dirty"
    else
        rm -f -- "$temporary"
    fi
}

trend_points() {
    local role=$1 name=$2 identity=$3
    printf '{"name":"%s","points":[' "$name"
    {
        awk -v id="$identity" '$1==id {print $2,$3,$4,$5,$6}' "$trend_history"
        if private_file "$trends/latest-$role" 160; then
            awk -v id="$identity" '$1==id {print $3,$4,$5,$6,$7}' "$trends/latest-$role"
        fi
    } | sort -k1,1n | awk '!seen[$0]++' | tail -n 16 | awk '
        {printf "%s{\"time\":%s,\"temperature_c\":%s,\"reallocated_sectors\":%s,\"pending_sectors\":%s,\"uncorrectable_sectors\":%s}",
                comma,$1,$2,$3,$4,$5; comma=","}'
    printf ']}'
}

trend_publish() {
    local name0=$1 key0=$2 name1=$3 key1=$4 temporary
    temporary=$(mktemp "$trends/.status.XXXXXX") || return 1
    if {
        printf '{"schema":1,"disks":['
        if [ -n "$key0" ]; then trend_points 0 "$name0" "$key0"; fi
        if [ -n "$key1" ]; then
            if [ -n "$key0" ]; then printf ','; fi
            trend_points 1 "$name1" "$key1"
        fi
        printf ']}\n'
    } >"$temporary" && chmod 0644 "$temporary" && mv -f -- "$temporary" "$trends/status.json"; then
        return 0
    fi
    rm -f -- "$temporary"
    return 1
}
