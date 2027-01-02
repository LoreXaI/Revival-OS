#!/bin/sh
# Shared data service policy readers and adapter transactions.

policy_error() {
    printf '%s\n' "${1:-Invalid data service policy}" >&2
    return 1
}

policy_invalid() {
    printf '%s\n' "$1" >&2
    return 2
}

policy_exists() {
    [ -e "$1" ] || [ -L "$1" ]
}

policy_regular() {
    [ -f "$1" ] && [ ! -L "$1" ] && ls -ldn -- "$1" |
        awk '$1=="-rw-------" && $2==1 && $3==0 && $4==0 {ok=1} END {exit !ok}'
}

policy_directory() {
    [ -d "$1" ] && [ ! -L "$1" ] && ls -ldn -- "$1" |
        awk '$1=="drwx------" && $3==0 && $4==0 {ok=1} END {exit !ok}'
}

# Read only the owned, bounded document. Preserve empty values and reject text
# which would otherwise be dropped by the shell or silently normalized.
policy_parse() {
    [ "$(wc -c < "$1")" -le 4096 ] &&
        tr -d '\000' < "$1" | cmp -s - "$1" &&
        [ "$(tail -c 1 "$1" | wc -l)" -eq 1 ] &&
        LC_ALL=C awk -F '	' -v keys="$2" -v optional="${4:-}" -v fallback="${5:-}" \
            -v optional2="${6:-}" -v fallback2="${7:-}" '
            BEGIN {
                count=split(keys, order, " ")
                for(i=1;i<=count;i++) allowed[order[i]]=1
                if (optional != "") allowed[optional]=1
                if (optional2 != "") allowed[optional2]=1
            }
            NF!=2 || !($1 in allowed) || ($1 in values) || $2 ~ /[^ -~]/ {bad=1; next}
            {values[$1]=$2}
            END {
                if (bad || NR!=count+(optional in values)+(optional2 in values)) exit 1
                for(i=1;i<=count;i++) print values[order[i]]
                if (optional != "") print ((optional in values) ? values[optional] : fallback)
                if (optional2 != "") print ((optional2 in values) ? values[optional2] : fallback2)
            }
        ' "$1" > "$3"
}

policy_uint() {
    case "$1" in 0) return 0 ;; ''|0*|*[!0-9]*) return 1 ;; esac
    [ "${#1}" -le "${#2}" ] && [ "$1" -le "$2" ]
}

policy_bool() {
    [ "$1" = true ] || [ "$1" = false ]
}

policy_samba_values() {
    printf '%s
' "$smb_share" | grep -Eq '^[A-Za-z0-9][A-Za-z0-9_-]{0,31}$' || return 1
    case "$(printf '%s' "$smb_share" | tr A-Z a-z)" in global|homes|printers|ipc|admin) return 1 ;; esac
    { [ "$smb_directory" = . ] ||
        printf '%s
' "$smb_directory" | grep -Eq '^[A-Za-z0-9][A-Za-z0-9 ._-]{0,63}$'; } ||
        return 1
    case "$smb_directory" in *' ') return 1 ;; esac
    { [ "$smb_cipher" = ccm ] || [ "$smb_cipher" = gcm ]; } &&
        { [ "$smb_encryption" = if_required ] || [ "$smb_encryption" = required ]; } &&
        { [ "$smb_signing" = default ] || [ "$smb_signing" = mandatory ]; }
}

policy_samba_read() {
    smb_share=data smb_directory=. smb_cipher=ccm smb_encryption=if_required smb_signing=mandatory
    if policy_exists "$1"; then
        policy_regular "$1" &&
            policy_parse "$1" 'share_name share_directory cipher_preference' "$2" \
                encryption_policy if_required signing_policy mandatory &&
            { IFS= read -r smb_share && IFS= read -r smb_directory &&
                IFS= read -r smb_cipher && IFS= read -r smb_encryption &&
                IFS= read -r smb_signing; } < "$2" ||
            return 1
    fi
    policy_samba_values
}

policy_samba_render() {
    private_base=$2
    rendered_directory=/srv/revival/data
    if [ "$smb_directory" != . ]; then rendered_directory=$rendered_directory/$smb_directory; fi
    case "$smb_cipher" in
        ccm) ciphers='AES-128-CCM, AES-128-GCM, AES-256-GCM, AES-256-CCM' ;;
        gcm) ciphers='AES-128-GCM, AES-128-CCM, AES-256-GCM, AES-256-CCM' ;;
        *) return 1 ;;
    esac
    sed -e "/^\[global\]$/,/^\[data\]$/s|^    server smb encrypt = if_required$|    server smb encrypt = $5|" \
        -e "/^\[global\]$/,/^\[data\]$/s|^    server signing = mandatory$|    server signing = $6|" \
        -e "s|^    private dir = .*|    private dir = $private_base/private|" \
        -e "s|^    state directory = .*|    state directory = $private_base/state|" \
        -e "s|^    read only = yes$|    read only = $3|" \
        -e "s|^\[data\]$|[$smb_share]|" \
        -e "s|^    path = /srv/revival/data$|    path = $rendered_directory|" \
        -e "s|^    server smb3 encryption algorithms = .*|    server smb3 encryption algorithms = $ciphers|" \
        "$1" > "$4" &&
        grep -Fxq "[$smb_share]" "$4" &&
        grep -Fxq "    path = $rendered_directory" "$4" &&
        grep -Fxq "    server smb3 encryption algorithms = $ciphers" "$4" &&
        grep -Fxq "    server signing = $6" "$4" &&
        awk -v global_policy="$5" -v share="[$smb_share]" '
            /^\[/ {section=$0}
            /^    server smb encrypt = / {
                if (section == "[global]" && $0 == "    server smb encrypt = " global_policy) global++
                else if (section == share && $0 == "    server smb encrypt = required") primary++
                else bad=1
            }
            END {exit (bad || global != 1 || primary != 1)}
        ' "$4" &&
        grep -Fxq '    guest ok = no' "$4" &&
        grep -Fxq "    private dir = $private_base/private" "$4" &&
        grep -Fxq "    state directory = $private_base/state" "$4" &&
        grep -Fxq "    read only = $3" "$4"
}

policy_samba_check() {
    # Validate the generated policy when the listener and its runtime directories
    # are absent. Only the disposable parser invocation uses these paths.
    /usr/bin/testparm -s "$1" "--option=state directory=$2" "--option=cache directory=$2" \
        "--option=lock directory=$2" "--option=pid directory=$2" >/dev/null
}

policy_torrent_values() {
    policy_uint "$torrent_upload" 1048576 && policy_uint "$torrent_download" 1048576 &&
        policy_uint "$torrent_port" 65535 &&
        { [ "$torrent_port" -eq 0 ] || [ "$torrent_port" -ge 1024 ]; }
}

policy_torrent_read() {
    torrent_upload=0 torrent_download=0 torrent_port=0
    if policy_exists "$1"; then
        policy_regular "$1" &&
            policy_parse "$1" 'upload_kib download_kib listen_port' "$2" &&
            { IFS= read -r torrent_upload && IFS= read -r torrent_download && IFS= read -r torrent_port; } < "$2" ||
            return 1
    fi
    policy_torrent_values
}

# Keep administrative ports reserved even while their listeners are offline.
policy_torrent_web_ports() (
    observer=/var/lib/revival-state/observer
    policy_exists "$observer" || return 0
    policy_directory "$observer" || return 1
    web_access=$observer/web-access
    auto_port=$observer/auto-port
    trial=/run/revival-observer-service/listener-trial
    if policy_exists "$web_access" || policy_exists "$auto_port" ||
        policy_exists "$observer/native" || policy_exists "$trial"; then
        [ -r /usr/lib/revival/web-access-policy.sh ] || return 1
        . /usr/lib/revival/web-access-policy.sh
    fi
    if policy_exists "$web_access"; then
        policy_regular "$web_access" && [ "$(wc -c < "$web_access")" -le 40 ] &&
            [ "$(wc -l < "$web_access")" -eq 1 ] &&
            read -r web_network web_port web_mtls extra < "$web_access" && [ -z "$extra" ] &&
            valid_web_policy "$web_network" "$web_port" "$web_mtls" || return 1
        printf '%s %s\n' "$web_port" "$web_mtls"
    fi
    if policy_exists "$auto_port" || policy_exists "$observer/native"; then
        native_store=$(web_autonomous_store "$observer") || return 1
        saved=$(web_saved_listener "$native_store/auto-port") || return 1
        printf '%s\n' "${saved%% *}"
        if [ "$native_store" != "$observer" ]; then
            web_migrated_mtls_port "$native_store" || return 1
        fi
    fi
    if policy_exists "$trial"; then
        read -r uptime _ < /proc/uptime || return 1
        uptime=${uptime%%.*}
        case "$uptime" in ''|*[!0-9]*) return 1 ;; esac
        if web_active_listener_trial "$trial" "$uptime"; then printf '%s\n' "$port"; fi
    fi
)

policy_torrent_interval() {
    torrent_first=$torrent_port torrent_last=$torrent_port_end
    if [ "$torrent_first" -eq 0 ]; then torrent_first=6881 torrent_last=6999; fi
    if [ "$torrent_last" -eq 0 ]; then torrent_last=$torrent_first; fi
}

policy_torrent_saved_range() (
    policy_torrent_read "$1/rtorrent-settings" "$2" &&
        policy_torrent_preferences_read "$1/rtorrent-preferences" "$2" || return 1
    policy_torrent_interval
    printf '%s %s\n' "$torrent_first" "$torrent_last"
)

policy_torrent_peer_range() (
    policy_torrent_interval
    first=$torrent_first last=$torrent_last
    reserved=$(policy_torrent_web_ports) || return 1
    for port in 2222 8443 $reserved; do
        policy_uint "$port" 65535 || return 1
        if [ "$port" -ge "$first" ] && [ "$port" -le "$last" ]; then return 2; fi
    done
    # Leave native port selection for the inherited range. For an explicitly
    # configured range, refuse other listeners across the complete interval.
    [ "$torrent_port" -ne 0 ] && [ -n "$1" ] || return 0
    inodes=$(policy_torrent_socket_inodes "$1" "$first" "$last" tcp) || return 1
    policy_torrent_socket_conflicts "$inodes" "${2:-}"
)

policy_torrent_dht_port() (
    [ "$torrent_dht_port" -ne 0 ] || return 0
    # DHT is UDP. A TCP listener on the same number does not contend for it.
    [ -n "$1" ] || return 0
    inodes=$(policy_torrent_socket_inodes "$1" "$torrent_dht_port" "$torrent_dht_port" udp) || return 1
    policy_torrent_socket_conflicts "$inodes" "${2:-}"
)

policy_torrent_socket_inodes() (
    . /etc/revival/network-common
    unicast_ipv4 "$1" || return 1
    address_hex=$(printf '%02X%02X%02X%02X' "$d" "$c" "$b" "$a")
    first=$2 last=$3 protocol=$4 exact=${5:-no}
    case "$protocol" in
        tcp) set -- /proc/net/tcp; ipv6=/proc/net/tcp6 ;;
        udp) set -- /proc/net/udp; ipv6=/proc/net/udp6 ;;
        *) return 1 ;;
    esac
    if [ -r "$ipv6" ]; then set -- "$@" "$ipv6"; fi
    awk -v local="$address_hex" -v first="$first" -v last="$last" \
        -v protocol="$protocol" -v exact="$exact" '
        function hex(text, value, i, digit) {
            for (i=1; i<=length(text); i++) {
                digit=index("0123456789ABCDEF", substr(text, i, 1))
                if (!digit) return -1
                value=value*16+digit-1
            }
            return value
        }
        BEGIN { mapped="0000000000000000FFFF0000"; any6="00000000000000000000000000000000" }
        (protocol=="udp" && (exact=="no" || $3~/^0+:0000$/)) ||
        (protocol=="tcp" && $4=="0A") {
            split($2, endpoint, ":")
            port=hex(endpoint[2])
            if (port>=first && port<=last &&
                (endpoint[1]==local || endpoint[1]==(mapped local) ||
                 (exact=="no" && (endpoint[1]=="00000000" ||
                  endpoint[1]==(mapped "00000000") || endpoint[1]==any6))))
                print $10
        }
    ' "$@"
)

policy_torrent_socket_conflicts() (
    for inode in $1; do
        [ -n "$2" ] && "$2" config-owns-peer-socket "$inode" || return 2
    done
)

policy_torrent_bind_address() (
    if ! policy_exists /run/interface; then
        [ "${1:-}" = optional ] && [ "$torrent_bind" = auto ] && return 0
        return 2
    fi
    . /etc/revival/network-common
    policy_regular /run/interface &&
        read -r iface address mode extra </run/interface &&
        printf '%s %s %s\n' "$iface" "$address" "$mode" | cmp -s - /run/interface || return 1
    case "$iface:$mode:$extra" in eth0:dhcp:|eth1:dhcp:|eth0:static:|eth1:static:) ;; *) return 2 ;; esac
    unicast_ipv4 "$address" || return 1
    [ "$torrent_bind" = auto ] || [ "$torrent_bind" = "$iface" ] || return 2
    current=$(/usr/libexec/revival/network-native current) || return 2
    case "$current" in "$iface $address $mode "*) ;; *) return 2 ;; esac
    printf '%s\n' "$address"
)

policy_torrent_name() {
    [ -z "$1" ] || printf '%s\n' "$1" | grep -Eq '^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$'
}

policy_torrent_preferences_values() {
    policy_torrent_name "$torrent_subdir" && policy_torrent_name "$torrent_session_subdir" &&
        policy_uint "$torrent_upload_slots" 1024 && policy_uint "$torrent_download_slots" 1024 &&
        policy_uint "$torrent_max_connections" 4096 && policy_uint "$torrent_port_end" 65535 &&
        policy_uint "$torrent_dht_port" 65535 &&
        { [ "$torrent_dht_port" -eq 0 ] || [ "$torrent_dht_port" -ge 1024 ]; } &&
        { [ "$torrent_port_end" -eq 0 ] ||
          { [ "$torrent_port" -ge 1024 ] && [ "$torrent_port_end" -ge "$torrent_port" ]; }; } || return 1
    case "$torrent_bind" in auto|eth0|eth1) return 0 ;; *) return 1 ;; esac
}

policy_torrent_preferences_read() {
    torrent_subdir= torrent_upload_slots=0 torrent_download_slots=0
    torrent_bind=auto torrent_port_end=0 torrent_max_connections=0 torrent_session_subdir= torrent_dht_port=0
    if policy_exists "$1"; then
        basic_fields='download_subdir upload_slots download_slots'
        advanced_fields='listen_port_end bind_interface max_connections session_subdir'
        policy_regular "$1" || return 1
        if policy_parse "$1" "$basic_fields $advanced_fields dht_port" "$2" ||
            policy_parse "$1" "$basic_fields $advanced_fields" "$2"; then
            {
                IFS= read -r torrent_subdir && IFS= read -r torrent_upload_slots && IFS= read -r torrent_download_slots &&
                    IFS= read -r torrent_port_end && IFS= read -r torrent_bind && IFS= read -r torrent_max_connections &&
                    IFS= read -r torrent_session_subdir
            } < "$2" || return 1
            if [ "$(wc -l < "$2")" -eq 8 ]; then
                torrent_dht_port=$(tail -n 1 "$2")
            fi
        else
            policy_parse "$1" "$basic_fields" "$2" &&
                {
                    IFS= read -r torrent_subdir && IFS= read -r torrent_upload_slots && IFS= read -r torrent_download_slots
                } < "$2" || return 1
        fi
    fi
    policy_torrent_preferences_values
}

policy_torrent_session() (
    # p2 is already verified by the adapter/launcher. A named session is
    # beneath a root-owned directory, wholly separate from the old profiles.
    base=$1/rtorrent
    policy_torrent_name "$torrent_session_subdir" || return 1
    parent=$base
    session=$base/managed-session
    if [ -n "$torrent_session_subdir" ]; then
        parent=$base/sessions
        session=$parent/$torrent_session_subdir
    fi
    for path in "$base" "$parent"; do
        if policy_exists "$path"; then
            [ ! -L "$path" ] && ls -ldn -- "$path" |
                awk '$1~/^drwx[r-]-[x-][r-]-[x-]$/ && $3==0 && $4==0 {ok=1} END {exit !ok}' ||
                return 1
        fi
    done
    if policy_exists "$session"; then [ -d "$session" ] && [ ! -L "$session" ] || return 1; fi
    awk -v root="$base" -v selected="$session" '
        $5==root || $5==selected || index($5,selected "/")==1 ||
            (index(selected,$5 "/")==1 && index($5,root "/")==1) {bad=1}
        END {exit bad}
    ' /proc/self/mountinfo || return 1
    printf '%s\n' "$session"
)

policy_client() (
    [ -n "$1" ] || return 0
    . /etc/revival/network-common
    unicast_ipv4 "$1" || return 1
    case "$a:$b" in 10:*|192:168|172:1[6-9]|172:2[0-9]|172:3[01]) return 0 ;; esac
    return 1
)

policy_client_read() {
    client=
    if policy_exists "$1"; then
        policy_regular "$1" && tr -d '\000' < "$1" | cmp -s - "$1" &&
            client=$(awk 'NR==1 && NF==1 {peer=$1} END {if (NR!=1 || !peer) exit 1; print peer}' "$1") &&
            policy_client "$client"
    fi
}

policy_stage_client() {
    [ -n "$1" ] || return 0
    if [ "$1" = "$2" ]; then
        cp -- "$3" "$4"
    else
        printf '%s\n' "$1" > "$4"
    fi
}

policy_marker() {
    marker=false
    if policy_exists "$1"; then
        policy_regular "$1" || return 1
        if [ -z "$2" ]; then
            [ ! -s "$1" ] || return 1
        else
            printf '%s\n' "$2" | cmp -s - "$1" || return 1
        fi
        marker=true
    fi
}

policy_torrent_cesa_read() {
    cesa=false
    cesa_supported=false
    if printf '%s\n' mv-sha1-default | cmp -s - /etc/revival/rtorrent-cesa-driver; then
        cesa_supported=true
        cesa=true
    elif printf '%s\n' mv-sha1 | cmp -s - /etc/revival/rtorrent-cesa-driver; then
        cesa_supported=true
    fi
    policy_marker "$1" enable || return 1
    if [ "$marker" = true ]; then
        cesa=$cesa_supported
    fi
    policy_marker "$2" disable || return 1
    if [ "$marker" = true ]; then
        cesa=false
    fi
}

cfg_start() {
    cfg_state=/var/lib/revival-state
    /usr/sbin/revival-state require || return 1
    cfg_work=$(mktemp -d /run/revival-config-data.XXXXXXXX) || return 1
    trap 'rm -rf -- "$cfg_work"' EXIT
    trap 'exit 1' HUP INT TERM
}

cfg_snapshot() {
    mkdir -- "$cfg_work/old" "$cfg_work/new" || return 1
    index=0
    for relative in "$@"; do
        index=$((index+1))
        native=$cfg_state/$relative
        if policy_exists "$native"; then
            policy_regular "$native" && [ "$(wc -c < "$native")" -le 4096 ] &&
                cp -- "$native" "$cfg_work/old/$index" || return 1
            digest=$(sha256sum "$cfg_work/old/$index") || return 1
            printf '%s %s\n' "$relative" "${digest%% *}" >> "$cfg_work/native"
        else
            printf '%s absent\n' "$relative" >> "$cfg_work/native"
        fi
    done
    digest=$(sha256sum "$cfg_work/native") || return 1
    cfg_native=${digest%% *}
}

cfg_revision() {
    printf '@native\t%s\n' "$cfg_native"
}

cfg_input() {
    head -c 4097 > "$cfg_work/input" &&
        policy_parse "$cfg_work/input" "$1" "$cfg_work/values" ||
        policy_invalid 'Malformed or incomplete settings document.'
}

cfg_expected() {
    [ -z "${REVIVAL_CONFIG_EXPECTED_NATIVE:-}" ] ||
        [ "$cfg_native" = "$REVIVAL_CONFIG_EXPECTED_NATIVE" ] ||
        policy_error 'Native settings changed before preparation; reload the configuration.'
}

cfg_current() {
    index=0
    for relative in $cfg_files; do
        index=$((index+1))
        native=$cfg_state/$relative
        previous=$cfg_work/old/$index
        if [ -f "$previous" ]; then
            policy_regular "$native" && cmp -s "$native" "$previous" || return 1
        elif policy_exists "$native"; then
            return 1
        fi
    done
}

cfg_install() {
    source=$1
    index=0
    for relative in $cfg_files; do
        index=$((index+1))
        native=$cfg_state/$relative
        desired=$source/$index
        if [ -f "$desired" ]; then
            if ! policy_regular "$native" || ! cmp -s "$native" "$desired"; then
                pending=$(mktemp "${native}.XXXXXXXX") || return 1
                if ! cat "$desired" > "$pending" || ! mv -fT -- "$pending" "$native"; then
                    rm -f -- "$pending"
                    return 1
                fi
            fi
        elif policy_exists "$native"; then
            rm -- "$native" || return 1
        fi
    done
    sync
}

cfg_apply() {
    cfg_expected || return 1
    no_change=true
    for previous in "$cfg_work"/old/* "$cfg_work"/new/*; do
        [ -e "$previous" ] || continue
        cmp -s "$cfg_work/old/${previous##*/}" "$cfg_work/new/${previous##*/}" || no_change=false
    done
    cfg_current || policy_error 'Native settings changed during preparation; reload the configuration.' || return 1
    [ "$no_change" != true ] || return 0
    cfg_stop || return 1
    if ! cfg_current; then
        cfg_restart_old || policy_error 'Previous service could not be restarted.'
        policy_error 'Native settings changed before installation; reload the configuration.'
    elif cfg_install "$cfg_work/new" && cfg_restart_new; then
        return 0
    else
        if cfg_install "$cfg_work/old"; then
            cfg_restart_old || policy_error 'Previous settings restored; service recovery failed.'
        else
            policy_error 'Native rollback failed; inspect state and service status.'
        fi
        policy_error 'Service settings were not applied.'
    fi
}
