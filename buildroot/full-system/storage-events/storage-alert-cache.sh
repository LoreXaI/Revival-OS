#!/bin/sh
# Bounded, boot-local storage alert shared by the admin UI and the PIC owner.
# The caller sets run to /run (or an isolated fixture directory).

storage_alert_id_valid() {
    [ "${#1}" -eq 32 ] || return 1
    case "$1" in *[!0-9a-f]*) return 1 ;; esac
}

storage_alert_read() {
    local file=$run/revival-storage-events/active-alert format extra trailer
    alert_id=
    [ -f "$file" ] && [ ! -L "$file" ] || return 1
    {
        IFS=' ' read -r format alert_stamp alert_severity alert_code alert_bay alert_id extra &&
        ! IFS= read -r trailer && [ -z "$trailer" ]
    } < "$file" || return 1
    [ "$format" = v2 ] && [ -z "$extra" ] && storage_alert_id_valid "$alert_id" || return 1
    case "$alert_stamp" in ''|*[!0-9]*|0[0-9]*) return 1 ;; esac
    [ "${#alert_stamp}" -le 12 ] || return 1
    case "$alert_severity" in info|warning|error) ;; *) return 1 ;; esac
    case "$alert_code" in
        smart-warning|smart-failure|disk-degrading|raid-degraded|raid-rebuild|space-low|volume-full) ;;
        raid-bbl|raid-bbl-overlap|raid-bbl-unknown) ;;
        filesystem-unavailable|heat|fan-fault|protective-shutdown|sata-errors|scsi-timeouts|ext4-errors) ;;
        *) return 1 ;;
    esac
    case "$alert_bay" in 1|2|3|4|-) ;; *) return 1 ;; esac
}

storage_alert_visible() {
    local now=$1
    [ "$now" -ge "$alert_stamp" ] &&
        { [ "$alert_severity" = error ] || [ "$((now - alert_stamp))" -le 330 ]; }
}

storage_alert_seen() {
    local list=$run/revival-storage-events/$1 line
    [ -f "$list" ] && [ ! -L "$list" ] || return 1
    while IFS= read -r line; do
        [ "$line" != "$alert_id" ] || return 0
    done < "$list"
    return 1
}

storage_alert_record() {
    local directory=$run/revival-storage-events list=$run/revival-storage-events/$1 temporary
    storage_alert_seen "$1" && return 0
    temporary=$(mktemp "$directory/.alert.XXXXXX") || return 1
    if {
        if [ -f "$list" ] && [ ! -L "$list" ]; then tail -n 31 -- "$list"; fi &&
        printf '%s\n' "$alert_id"
    } > "$temporary" && chmod "$2" "$temporary" && mv -fT -- "$temporary" "$list"; then
        return 0
    fi
    rm -f -- "$temporary"
    return 1
}

storage_alert_json() {
    local uptime rest acknowledged=false format
    if ! storage_alert_read || ! read -r uptime rest </proc/uptime ||
        ! storage_alert_visible "${uptime%%.*}"; then
        printf null
        return
    fi
    if storage_alert_seen alert-acknowledged; then acknowledged=true; fi
    [ "$alert_bay" != - ] || alert_bay=null
    format='{"id":"%s","severity":"%s","code":"%s","bay":%s,"acknowledged":%s}'
    printf "$format" "$alert_id" "$alert_severity" "$alert_code" "$alert_bay" "$acknowledged"
}
