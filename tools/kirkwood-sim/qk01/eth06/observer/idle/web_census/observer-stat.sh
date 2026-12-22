if [ "$verb" = observer-cycle ]; then
    # Limit stat to the store. Trial and certificate readers keep the original policy.
    observer_file_stat() {
        local meta
        [ ! -L "$1" ] && [ -e "$1" ] || return 1
        meta=$(stat -c '%f:%u:%g:%h' -- "$1") || return 1
        case "$2:$meta" in
            drwx------:41c0:0:0:*|-rw-------:8180:0:0:1) return 0 ;;
            *) return 1 ;;
        esac
    }
    observer_store_load "$store" || fail 4 legacy_identity
else
    web_load_autonomous_store "$store" || fail 4 legacy_identity
fi
