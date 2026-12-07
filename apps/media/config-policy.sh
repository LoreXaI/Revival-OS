#!/bin/sh

media_fields='enabled autostart friendly_name library_root directory content_type interface port profile indexing interval_hours respect_standby'
media_settings=apps/data/media/settings
media_defaults=/etc/revival/media-defaults.tsv

media_relative_path() {
    [ "${#1}" -le 192 ] &&
        printf '%s\n' "$1" | grep -Eq '^([A-Za-z0-9]([A-Za-z0-9_. -]{0,62}[A-Za-z0-9_.-])?/)*[A-Za-z0-9]([A-Za-z0-9_. -]{0,62}[A-Za-z0-9_.-])?$'
}

media_directories() {
    local remaining=$1 path previous accepted='' count=0
    [ "${#remaining}" -le 512 ] || return 1
    while :; do
        path=${remaining%%,*}
        media_relative_path "$path" || return 1
        count=$((count + 1))
        [ "$count" -le 8 ] || return 1
        previous=$accepted
        while [ -n "$previous" ]; do
            case "${previous%%,*}" in "$path"|"$path/"*) return 1 ;; esac
            case "$path" in "${previous%%,*}/"*) return 1 ;; esac
            previous=${previous#*,}
        done
        accepted=$accepted$path,
        [ "$path" != "$remaining" ] || break
        remaining=${remaining#*,}
    done
}

media_values() {
    policy_bool "$enabled" && policy_bool "$autostart" && policy_bool "$respect_standby" &&
        { [ "$enabled" = true ] || [ "$autostart" = false ]; } &&
        printf '%s\n' "$friendly_name" | grep -Eq '^[A-Za-z0-9][A-Za-z0-9_. -]{0,63}$' &&
        { [ -z "$library_root" ] || { [ "${#library_root}" -le 192 ] &&
            [ "${library_root#/}" != "$library_root" ] && media_relative_path "${library_root#/}"; }; } &&
        { [ -z "$directory" ] || media_directories "$directory"; } &&
        { [ "$enabled" = false ] || { [ -n "$library_root" ] && [ -n "$directory" ]; }; } &&
        policy_uint "$port" 65535 && [ "$port" -ge 1024 ] &&
        policy_uint "$interval_hours" 720 && [ "$interval_hours" -ge 1 ] &&
        [ "$profile" = minimal ] || return 1
    case "$content_type" in all|video|audio|photos) ;; *) return 1 ;; esac
    case "$interface" in eth0|eth1) ;; *) return 1 ;; esac
    case "$indexing" in manual|adaptive) ;; *) return 1 ;; esac
}

media_load() {
    {
        IFS= read -r enabled && IFS= read -r autostart && IFS= read -r friendly_name &&
        IFS= read -r library_root && IFS= read -r directory && IFS= read -r content_type &&
        IFS= read -r interface && IFS= read -r port && IFS= read -r profile &&
        IFS= read -r indexing && IFS= read -r interval_hours && IFS= read -r respect_standby
    } < "$1" && media_values
}

media_read() {
    local file=$1
    if policy_exists "$file"; then
        policy_regular "$file" || return 1
    else
        file=$media_defaults
    fi
    policy_parse "$file" "$media_fields" "$2" && media_load "$2"
}

media_volume_identity() {
    /usr/libexec/revival/media/media-storage inspect "$1" |
        /usr/libexec/revival/media/runtime identity "$1"
}

media_config_directory() (
    local root=$1 path
    for path in "$root/apps" "$root/apps/data" "$root/apps/data/media"; do
        if ! policy_exists "$path"; then
            [ "${2:-}" != existing ] || return 0
            mkdir -m 0700 -- "$path" || return 1
        fi
        policy_directory "$path" || return 1
    done
)
