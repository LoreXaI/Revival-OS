# Guest only, invoked after the original synthetic fixture checks
state() {
    echo STATE "$1"
    cat /proc/mdstat
    for attr in array_state metadata_version degraded sync_action last_sync_action mismatch_cnt; do
        cat "$md/$attr" > /tmp/attr
        echo MD "$attr" "$(cat /tmp/attr)"
    done
    for letter in sdb sdc sdd sde; do
        r="$md/dev-${letter}3"
        if ! test -d "$r"; then continue; fi
        echo DEVICE "$letter"
        for attr in state errors slot offset bad_blocks unacknowledged_bad_blocks; do
            echo ATTR "$attr"
            cat "$r/$attr"
        done
        echo DEVICE-END
    done
    echo STATE-END "$1"
}
examine() {
    echo META "$1"
    for letter in "$peer" "$2"; do
        mdadm --examine "/dev/${letter}3"
    done
    echo META-END "$1"
}
