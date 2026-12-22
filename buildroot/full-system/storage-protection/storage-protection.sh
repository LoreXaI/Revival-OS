# Decisions belong to this boot only. Never persist or export protect_token.
# The trusted publisher replaces both regular files, never edits them in place.
storage_unsettled() {
    [ -e "$1/pending" ] || [ -L "$1/pending" ] ||
        [ -e "$1/overflow" ] || [ -L "$1/overflow" ]
}

storage_decimal() {
    case "$1" in
        0) return 0 ;;
        ''|0*|*[!0-9]*) return 1 ;;
    esac
    [ "${#1}" -lt 19 ] ||
        { [ "${#1}" = 19 ] && [ "$1" \< 9223372036854775808 ]; }
}

storage_last_block() {
    storage_decimal "$2" || return 1
    if [ "$1" = 1 ]; then [ "$2" = "$3" ]; else [ "$2" -lt "$3" ]; fi
}

storage_bound_gate() {
    local LC_ALL=C root=$1 proof gate version rev ino stamp p i m c s lp li lm lc ls extra
    local expected meta prefix uptime second
    # Keep both inodes alive through the final path checks. One stat for the
    # two open files. The size check rejects extra lines and embedded NULs.
    IFS= read -r proof <&4 && IFS= read -r gate <&3 || return 1
    IFS=' ' read -r version rev ino stamp p i m c s lp li lm lc ls extra <<EOF
$proof
EOF
    [ "$version" = v1 ] && [ -z "$extra" ] &&
        storage_decimal "$rev" && [ "$rev" != 0 ] &&
        storage_decimal "$ino" && [ "$ino" != 0 ] &&
        storage_decimal "$stamp" && [ "${#stamp}" -le 12 ] || return 1
    case "$p:$i:$m:$c:$s" in
        [01]:[01]:[01]:[01]:[01]) ;;
        *) return 1 ;;
    esac
    storage_last_block "$p" "$lp" "$rev" && storage_last_block "$i" "$li" "$rev" &&
        storage_last_block "$m" "$lm" "$rev" && storage_last_block "$c" "$lc" "$rev" &&
        storage_last_block "$s" "$ls" "$rev" || return 1
    [ "$proof" = "v1 $rev $ino $stamp $p $i $m $c $s $lp $li $lm $lc $ls" ] &&
        [ "$gate" = "v1 $stamp $p $i $m $c $s" ] || return 1
    meta=$(stat -Lc '%u:%g:%h:%a:%s:%i' /proc/self/fd/3 /proc/self/fd/4) || return 1
    prefix=0:0:1:644
    expected="$prefix:$((${#gate}+1)):$ino
$prefix:$((${#proof}+1)):"
    [ "${meta#"$expected"}" != "$meta" ] || return 1
    IFS=' ' read -r uptime _ </proc/uptime || return 1
    uptime=${uptime%%.*}
    storage_decimal "$uptime" && [ "$uptime" -ge "$stamp" ] || return 1
    # No retry. Reject a replacement even if all the decision bits coincide.
    [ ! -L "$root/gate-proof" ] && [ ! -L "$root/gate" ] &&
        IFS= read -r second <"$root/gate-proof" && [ "$second" = "$proof" ] &&
        [ /proc/self/fd/4 -ef "$root/gate-proof" ] &&
        [ /proc/self/fd/3 -ef "$root/gate" ] || return 1
    if storage_unsettled "$root"; then return 0; fi
    if [ "$((uptime-stamp))" -gt 330 ]; then
        # The old pause still applies. Never grant a stale admission.
        [ "$p" = 1 ] || return 1
        protect_maintenance=0 protect_index=0
        return 0
    fi
    protect_fresh=1 protect_token=$proof
    protect_p2p=$p protect_index=$i protect_maintenance=$m protect_capacity=$c
    if [ "$((uptime-stamp))" -le 30 ]; then protect_shutdown=$s; fi
}

storage_guard() {
    local root=/run/revival-storage-protection
    protect_p2p=1 protect_index=1 protect_maintenance=1 protect_capacity=0 protect_shutdown=0
    protect_fresh=0 protect_token=
    [ -d "$root" ] && [ ! -L "$root" ] || return 1
    if storage_unsettled "$root"; then return 0; fi
    [ -f "$root/gate" ] && [ ! -L "$root/gate" ] &&
        [ -f "$root/gate-proof" ] && [ ! -L "$root/gate-proof" ] || return 1
    storage_bound_gate "$root" 3<"$root/gate" 4<"$root/gate-proof"
}

storage_guard_same() {
    [ -n "$1" ] && storage_guard && [ "$protect_fresh" = 1 ] && [ "$protect_token" = "$1" ]
}
