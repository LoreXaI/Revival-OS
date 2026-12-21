# Shared launcher/provisioning parser. Inputs are canonical and safe in Lighttpd's config.
# With a prefix, validate the address as a /32, derive its LAN and apply
# the same policy to that LAN. Keep both checks in a single awk process.
web_check_network() {
    awk -v prefix="$2" '
        function valid(value, part, i, address, width) {
            if (split(value,part,"[./]")!=5) return 0
            for(i=1;i<=5;i++)
                if(part[i]!~/^(0|[1-9][0-9]?[0-9]?)$/ || part[i]>255) return 0
            if(part[5]>32) return 0
            if(!(part[1]==10 && part[5]>=8 ||
                 part[1]==172 && part[2]>=16 && part[2]<=31 && part[5]>=12 ||
                 part[1]==192 && part[2]==168 && part[5]>=16)) return 0
            address=((part[1]*256+part[2])*256+part[3])*256+part[4]
            width=1
            for(i=part[5];i<32;i++) width*=2
            return address%width==0
        }
        NR!=1 {exit 1}
        prefix=="" {if (!valid($0)) exit 1; next}
        {
            if (!valid($0 "/32")) exit 1
            split($0,octet,"[.]")
            netmask=prefix
            for(i=1;i<=4;i++) {
                width=1
                for(bit=netmask;bit<8;bit++) width*=2
                octet[i]-=octet[i]%width
                netmask=netmask>8 ? netmask-8 : 0
            }
            network=sprintf("%d.%d.%d.%d/%d",octet[1],octet[2],octet[3],octet[4],prefix)
            if (!valid(network)) exit 1
            print network
        }
        END {if(!NR) exit 1}
    ' <<EOF
$1
EOF
}

valid_web_network() {
    web_check_network "$1" ""
}
valid_web_port() {
    case "$1" in ''|0*|*[!0-9]*) return 1 ;; esac
    [ "${#1}" -le 5 ] && [ "$1" -ge 1024 ] && [ "$1" -le 65535 ]
}
valid_web_policy() {
    valid_web_network "$1" && valid_web_port "$2" &&
        { [ "$3" = 0 ] || { valid_web_port "$3" && [ "$2" != "$3" ]; }; }
}

private_observer_file() {
    [ ! -L "$1" ] && [ -e "$1" ] && LC_ALL=C ls -ldn -- "$1" | awk -v mode="$2" '
        NR==1 && $1==mode && $3==0 && $4==0 && (substr(mode,1,1)=="d" || $2==1) { found=1 }
        END { exit !found }
    '
}

web_lan_address() {
    valid_web_network "$1/32" || {
        . /etc/revival/network-common
        valid_link_local "$1"
    }
}

web_current_lan() {
    private_observer_file /run/interface '-rw-------' || return 1
    current=$(/usr/libexec/revival/network-native current) || return 1
    set -- $current
    [ "$#" -eq 4 ] || return 1
    device=$1 address=$2 protocol=$3 prefix=$4
    case "$device" in eth0|eth1) ;; *) return 1 ;; esac
    [ "$(cat "/sys/class/net/$device/carrier" 2>/dev/null)" = 1 ] || return 1
    case "$prefix" in ''|0*|*[!0-9]*) return 1 ;; esac
    [ "${#prefix}" -le 2 ] && [ "$prefix" -le 32 ] || return 1
    case "$protocol" in
        link-local)
            . /etc/revival/network-common
            valid_link_local "$address" && [ "$prefix" = 16 ] || return 1
            network=169.254.0.0/16
            ;;
        dhcp|static)
            network=$(web_check_network "$address" "$prefix") || return 1
            ;;
        *) return 1 ;;
    esac
    printf '%s %s %s\n' "$device" "$address" "$network"
}

web_valid_bind() {
    case "$1" in auto|eth0|eth1) return 0 ;; esac
    web_lan_address "$1"
}

web_bind_matches() {
    case "$1" in auto|"$2"|"$3") return 0 ;; *) return 1 ;; esac
}

web_listener_token() {
    printf '%s\n' "$1" | grep -Eq '^[0-9a-f]{32}$'
}

# Read the same candidate for listener activation and the peer-port reservation.
web_active_listener_trial() {
    local trial_now=$2 extra=
    private_observer_file "$1" '-rw-------' &&
        read -r token port bind device address start expires extra < "$1" &&
        [ -z "$extra" ] && web_listener_token "$token" && valid_web_port "$port" &&
        web_valid_bind "$bind" && web_lan_address "$address" || return 1
    case "$device" in eth0|eth1) ;; *) return 1 ;; esac
    case "$start$expires" in *[!0-9]*) return 1 ;; esac
    [ -n "$start" ] && [ -n "$expires" ] &&
        [ "${#start}" -le 12 ] && [ "${#expires}" -le 12 ] &&
        [ "$start" -lt "$expires" ] && [ "$trial_now" -lt "$expires" ]
}

web_effective_listener() {
    local token port bind device address start expires
    if web_active_listener_trial "$1" "$2" &&
        [ "$2" -ge "$start" ] && [ "$3" = "$device" ] && [ "$4" = "$address" ]; then
        printf '%s %s\n' "$port" "$bind"
    else
        printf '%s\n' "$5"
    fi
}

web_limit_source() {
    local network=$1
    { valid_web_network "$network" || [ "$network" = 169.254.0.0/16 ]; } || return 1
    printf '\n$HTTP["remote-ip"] != "%s" {\n    url.access-deny = ("")\n}\n' "$network"
}

web_saved_listener() {
    private_observer_file "$1" '-rw-------' &&
        read -r port bind extra < "$1" && [ -z "$extra" ] && valid_web_port "$port" || return 1
    if [ -z "$bind" ]; then
        printf '%s\n' "$port" | cmp -s - "$1" || return 1
        bind=auto
    else
        web_valid_bind "$bind" && printf '%s %s\n' "$port" "$bind" | cmp -s - "$1" || return 1
    fi
    printf '%s %s\n' "$port" "$bind"
}

web_load_autonomous_store() {
    private_observer_file "$1" 'drwx------' || return 1
    web_store=$1
    if [ -e "$1/native" ] || [ -L "$1/native" ]; then
        web_store=$1/native
        private_observer_file "$web_store" 'drwx------' || return 1
    fi
    web_listener_policy=$(web_saved_listener "$web_store/auto-port")
}

web_autonomous_store() {
    web_load_autonomous_store "$1" || return 1
    printf '%s\n' "$web_store"
}

web_migrated_mtls_port() {
    private_observer_file "$1/mtls-port" '-rw-------' &&
        IFS= read -r fallback_port < "$1/mtls-port" &&
        { [ "$fallback_port" = 0 ] || valid_web_port "$fallback_port"; } &&
        printf '%s\n' "$fallback_port" | cmp -s - "$1/mtls-port" || return 1
    printf '%s\n' "$fallback_port"
}
