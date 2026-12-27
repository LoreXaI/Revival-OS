# Sourced by service wrappers under their existing management lock.
recovery_arm() {
    local temporary
    temporary=$(mktemp "$runtime/recovery-intent.XXXXXX") || return 1
    if printf '%s\n' "$1" >"$temporary" && mv -f -- "$temporary" "$runtime/recovery-intent"; then
        rm -f -- "$runtime/recovery-attempts"
        return
    fi
    rm -f -- "$temporary"
    return 1
}

recovery_disarm() {
    rm -f -- "$runtime/recovery-intent" "$runtime/recovery-attempts"
}

recovery_claim() {
    local attempts=0
    if [ -e /run/revival-supervision/maintenance ] || [ -e /run/revival-supervision/shutdown ]; then return 3; fi
    [ -f "$runtime/recovery-intent" ] && [ ! -L "$runtime/recovery-intent" ] &&
        printf '%s\n' "$1" | cmp -s - "$runtime/recovery-intent" || return 3
    if [ -e "$runtime/recovery-attempts" ]; then
        IFS= read -r attempts <"$runtime/recovery-attempts" || return 3
    fi
    case "$attempts" in
        0|1|2) recovery_previous=$attempts; printf '%s\n' "$((attempts + 1))" >"$runtime/recovery-attempts" ;;
        3) return 4 ;;
        *) return 3 ;;
    esac
}

# Called under the service lock, only by the existing SMB/NFS recover path.
# Lease removal, link-local fallback and network trials are not crash retries.
recovery_lan() {
    local dev proto extra
    [ ! -e /run/revival-network-edit/pending ] &&
        [ ! -e /run/revival-supervision/maintenance ] &&
        [ ! -e /run/revival-supervision/shutdown ] &&
        [ -s /run/interface ] &&
        read -r dev recovery_address proto extra < /run/interface || return 3
    case "$dev:$proto:$extra" in
        eth0:dhcp:|eth1:dhcp:|eth0:static:|eth1:static:) ;;
        *) return 3 ;;
    esac
    case "$recovery_address" in ''|169.254.*) return 3 ;; esac
    . /etc/revival/network-common
    unicast_ipv4 "$recovery_address" || return 3
}

# A completed move of a live listener is not a crash. Keep every earlier
# failure charged. If interrupted before this point the claim stays charged.
recovery_moved() {
    [ "${moving_listener:-}" = yes ] || return 0
    printf '%s\n' "$recovery_previous" >"$runtime/recovery-attempts"
}
