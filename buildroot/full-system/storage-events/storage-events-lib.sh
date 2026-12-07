#!/bin/sh
# Shared paths and verified runtime directories for the passive storage monitors.
run=/run
sys=/sys
proc=/proc
dev=/dev
state=/var/lib/revival-state
runtime=$run/revival-storage-events
history=$runtime/history.tsv
notify=/usr/libexec/revival/storage-event
md_hook=/usr/libexec/revival/storage-md-event
mdadm_binary=/sbin/mdadm
boot=$proc/sys/kernel/random/boot_id

private_file() {
    [ -f "$1" ] && [ ! -L "$1" ] &&
        ls -ldn -- "$1" | awk -v bytes="$2" '
            $1=="-rw-------" && $2==1 && $3==0 && $4==0 && $5<=bytes {ok=1}
            END {exit !ok}'
}

guard_runtime() {
    [ "$(id -u)" = 0 ] || return 1
    [ -d "$runtime" ] && [ ! -L "$runtime" ] || return 1
    ls -ldn -- "$runtime" | awk '$1=="drwxr-xr-x" && $3==0 && $4==0 {ok=1} END {exit !ok}'
}

take_lock() {
    local descriptor=$1 seconds=$2 elapsed=0
    while ! flock -n "$descriptor"; do
        [ "$elapsed" -lt "$seconds" ] || return 1
        sleep 1
        elapsed=$((elapsed + 1))
    done
}

atomic_line() {
    local file=$1 temporary
    shift
    temporary=$(mktemp "$runtime/.status.XXXXXX") || return 1
    if printf '%s\n' "$*" > "$temporary" && mv -f -- "$temporary" "$file"; then
        return 0
    fi
    rm -f -- "$temporary"
    return 1
}

uptime_seconds() {
    local value rest
    read -r value rest < "$proc/uptime" || return 1
    value=${value%%.*}
    case "$value" in ''|*[!0-9]*) return 1 ;; esac
    printf '%s\n' "$value"
}
