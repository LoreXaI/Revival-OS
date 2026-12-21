# The evaluator publishes only trusted runtime files. Gates never depend on an
# authenticated user's acknowledgement of an alert.
storage_guard() {
    local version stamp extra uptime p2p index maintenance capacity shutdown
    protect_p2p=0 protect_index=0 protect_maintenance=0 protect_capacity=0 protect_shutdown=0 protect_fresh=0
    if [ -e /run/revival-storage-protection/pending ] || [ -e /run/revival-storage-protection/overflow ]; then
        protect_p2p=1 protect_index=1 protect_maintenance=1
        return 0
    fi
    [ -r /run/revival-storage-protection/gate ] || return 1
    IFS=' ' read -r version stamp p2p index maintenance capacity shutdown extra \
        </run/revival-storage-protection/gate || return 1
    [ "$version" = v1 ] && [ -z "$extra" ] || return 1
    case "$stamp" in ''|*[!0-9]*|?????????????*) return 1 ;; esac
    case "$p2p:$index:$maintenance:$capacity:$shutdown" in
        [01]:[01]:[01]:[01]:[01]) ;;
        *) return 1 ;;
    esac
    IFS=' ' read -r uptime _ </proc/uptime || return 1
    uptime=${uptime%%.*}
    [ "$uptime" -ge "$stamp" ] || return 1
    if [ "$((uptime-stamp))" -gt 330 ]; then
        # A stale snapshot cannot authorize a restart or automatic poweroff.
        protect_p2p=$p2p
        [ "$protect_p2p" = 1 ]
        return
    fi
    protect_fresh=1
    protect_p2p=$p2p protect_index=$index protect_maintenance=$maintenance protect_capacity=$capacity
    if [ "$((uptime-stamp))" -le 30 ]; then protect_shutdown=$shutdown; fi
}
