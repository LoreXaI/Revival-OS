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
        0|1|2) printf '%s\n' "$((attempts + 1))" >"$runtime/recovery-attempts" ;;
        3) return 4 ;;
        *) return 3 ;;
    esac
}
