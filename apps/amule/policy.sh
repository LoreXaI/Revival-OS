#!/bin/sh

amule_fields='enabled autostart nickname ed2k kad tcp_port udp_port bind_interface max_connections max_sources connections_per_five_seconds download_kib upload_kib queue_size obfuscation incoming_dir temp_dir min_free_mib'
amule_settings=apps/data/amule/settings
amule_runtime=/run/revival-amule
amule_payload=/run/revival-apps/amule/payload
amule_port_ec=14712
amule_port_api=14713
amule_gateway=/run/revival-amule-gateway

amule_between() {
    policy_uint "$1" "$3" && [ "$1" -ge "$2" ]
}

amule_name() {
    printf '%s\n' "$1" | grep -Eq '^[A-Za-z0-9][A-Za-z0-9._-]{0,47}$'
}

amule_values() {
    policy_bool "$enabled" && policy_bool "$autostart" &&
        { [ "$enabled" = true ] || [ "$autostart" = false ]; } &&
        printf '%s\n' "$nickname" | grep -Eq '^[A-Za-z0-9][_ .A-Za-z0-9-]{0,31}$' &&
        policy_bool "$ed2k" && policy_bool "$kad" && policy_bool "$obfuscation" &&
        amule_between "$tcp_port" 1024 65532 && amule_between "$udp_port" 1024 65535 &&
        [ "$udp_port" -ne "$((tcp_port + 3))" ] &&
        amule_between "$max_connections" 10 300 && amule_between "$max_sources" 10 400 &&
        amule_between "$connections_per_five_seconds" 1 50 &&
        amule_between "$download_kib" 0 32767 && amule_between "$upload_kib" 0 32767 &&
        amule_between "$queue_size" 1 50 && amule_between "$min_free_mib" 128 65535 &&
        amule_name "$incoming_dir" && amule_name "$temp_dir" &&
        [ "$incoming_dir" != "$temp_dir" ] || return 1
    case "$bind_interface" in auto|eth0|eth1) return 0 ;; *) return 1 ;; esac
}

amule_load() {
    {
        IFS= read -r enabled && IFS= read -r autostart && IFS= read -r nickname &&
        IFS= read -r ed2k && IFS= read -r kad && IFS= read -r tcp_port &&
        IFS= read -r udp_port && IFS= read -r bind_interface && IFS= read -r max_connections &&
        IFS= read -r max_sources && IFS= read -r connections_per_five_seconds &&
        IFS= read -r download_kib && IFS= read -r upload_kib && IFS= read -r queue_size &&
        IFS= read -r obfuscation && IFS= read -r incoming_dir && IFS= read -r temp_dir &&
        IFS= read -r min_free_mib
    } < "$1" && amule_values
}

amule_read() {
    local file=$1
    if policy_exists "$file"; then
        policy_regular "$file" || return 1
    else
        file=/etc/revival/amule-defaults.tsv
    fi
    policy_parse "$file" "$amule_fields" "$2" && amule_load "$2"
}

amule_config_directory() (
    local root=$1 path
    for path in "$root/apps" "$root/apps/data" "$root/apps/data/amule"; do
        if ! policy_exists "$path"; then mkdir -m 0700 -- "$path" || return 1; fi
        policy_directory "$path" || return 1
    done
)

amule_address() (
    torrent_bind=$bind_interface
    policy_torrent_bind_address "${1:-}"
)

amule_ports() (
    local address=$1 scratch=$2 state=/var/lib/revival-state reserved first last port inodes
    reserved=$(policy_torrent_web_ports) || return 1
    for port in 22 80 111 139 443 445 2049 2222 8443 9443 "$amule_port_ec" "$amule_port_api" $reserved; do
        [ "$tcp_port" -ne "$port" ] || return 1
    done
    read -r first last <<EOF
$(policy_torrent_saved_range "$state" "$scratch")
EOF
    policy_uint "$first" 65535 && policy_uint "$last" 65535 &&
        { [ "$tcp_port" -lt "$first" ] || [ "$tcp_port" -gt "$last" ]; } || return 1
    policy_torrent_preferences_read "$state/rtorrent-preferences" "$scratch" &&
        [ "$udp_port" -ne "$torrent_dht_port" ] && [ "$((tcp_port + 3))" -ne "$torrent_dht_port" ] || return 1
    [ -n "$address" ] || return 0
    inodes=$(policy_torrent_socket_inodes "$address" "$tcp_port" "$tcp_port" tcp) &&
        policy_torrent_socket_conflicts "$inodes" /usr/sbin/revival-amule || return 1
    for port in "$udp_port" "$((tcp_port + 3))"; do
        inodes=$(policy_torrent_socket_inodes "$address" "$port" "$port" udp) &&
            policy_torrent_socket_conflicts "$inodes" /usr/sbin/revival-amule || return 1
    done
)
