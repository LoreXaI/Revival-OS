if [ "$verb" = observer-cycle ]; then
    if selection=$(/usr/libexec/revival-observer/store-read); then
        case "$selection" in
            'base '*) web_store=$store ;;
            'native '*) web_store=$store/native ;;
            *) fail 4 legacy_identity ;;
        esac
        web_listener_policy=${selection#* }
    else
        [ "$?" = 3 ] || fail 4 legacy_identity
        web_load_autonomous_store "$store" || fail 4 legacy_identity
    fi
else
    web_load_autonomous_store "$store" || fail 4 legacy_identity
fi
